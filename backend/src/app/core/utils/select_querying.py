from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Set
from datetime import date, datetime
from enum import Enum as PyEnum
from typing import Protocol, TypeVar, cast, runtime_checkable

from fastapi import HTTPException
from loguru import logger
from sqlalchemy import Enum as SAEnum
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import DeclarativeBase, Mapper
from sqlalchemy.sql import Select, sqltypes
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.types import TypeEngine

# ---------- Typing helpers ----------

Coerced = bool | int | float | str | datetime | date | PyEnum  # Allowed value types after coercion

# Mapped class type (class objects deriving from DeclarativeBase)
ModelCls = type[DeclarativeBase]


@runtime_checkable
class _HasMultiItems(Protocol):
    """Protocol for objects (e.g., Starlette QueryParams) exposing .multi_items()."""

    def multi_items(self) -> Iterable[tuple[str, str]]: ...


# SQLAlchemy typing shorthands
BoolClause = ColumnElement[bool]  # Boolean expression type
ScalarElem = ColumnElement[Coerced]  # Scalar column/expression type

# ----- Structural protocols for SQLAlchemy operations -----

T_in = TypeVar("T_in", bound=Coerced, contravariant=True)  # For IN operation values
T_ord = TypeVar("T_ord", bound=Coerced)  # For ORDER BY operation values


@runtime_checkable
class _SupportsIn(Protocol[T_in]):
    """Protocol for columns supporting the `.in_()` method."""

    def in_(self, __other: Iterable[T_in]) -> BoolClause: ...


@runtime_checkable
class _SupportsNull(Protocol):
    """Protocol for columns supporting null checks (`is_` and `is_not`)."""

    def is_(self, __other: None) -> BoolClause: ...
    def is_not(self, __other: None) -> BoolClause: ...


@runtime_checkable
class _SupportsLike(Protocol):
    """Protocol for columns supporting LIKE/ILIKE string matching."""

    def like(self, __other: str) -> BoolClause: ...
    def ilike(self, __other: str) -> BoolClause: ...


@runtime_checkable
class _SupportsOrder(Protocol[T_ord]):
    """Protocol for columns supporting ordering (`asc`/`desc`)."""

    def asc(self) -> ColumnElement[T_ord]: ...
    def desc(self) -> ColumnElement[T_ord]: ...


# A callable taking a Python value and returning a SQLAlchemy boolean clause
OpFunc = Callable[[Coerced], BoolClause]


def _binary_op_map(col: ScalarElem) -> dict[str, OpFunc]:
    """Map filter operators (eq, ne, lt, etc.) to SQLAlchemy expressions."""
    return {
        "eq": (lambda v: cast(BoolClause, col == v)),
        "ne": (lambda v: cast(BoolClause, col != v)),
        "lt": (lambda v: cast(BoolClause, col < v)),
        "lte": (lambda v: cast(BoolClause, col <= v)),
        "gt": (lambda v: cast(BoolClause, col > v)),
        "gte": (lambda v: cast(BoolClause, col >= v)),
    }


def _iter_params(params: Mapping[str, str]) -> Iterable[tuple[str, str]]:
    """Yield (key, value) pairs, using `.multi_items()` if available."""
    if isinstance(params, _HasMultiItems):
        return params.multi_items()
    return params.items()


def _column_map(sa_model: ModelCls) -> dict[str, ScalarElem]:
    """Return a mapping of column names to SQLAlchemy column attributes for the given model."""
    mapper = cast(Mapper[DeclarativeBase], sa_inspect(sa_model))
    return {c.key: cast(ScalarElem, getattr(sa_model, c.key)) for c in mapper.columns}


def _coerce_value(raw: str, column: ScalarElem) -> Coerced:
    """Convert a raw string value into the correct Python type based on the SQLAlchemy column type."""
    t: TypeEngine[Coerced] = cast(TypeEngine[Coerced], column.type)
    s = raw
    if isinstance(t, SAEnum):
        # If column was defined with a Python Enum class:
        enum_cls = getattr(t, "enum_class", None)
        if enum_cls is not None:
            # Accept names ("DE") or values (CountryEnum.DE.value)
            try:
                # Name lookup first (fast path when clients send "DE")
                if s in enum_cls.__members__:
                    return cast(Coerced, enum_cls.__members__[s])
                # Fallback to value lookup (when clients send "de" etc., if that's the value)
                return cast(Coerced, enum_cls(s))
            except Exception:
                allowed = ", ".join(enum_cls.__members__.keys())
                colname = getattr(column, "key", "enum field")
                raise HTTPException(
                    status_code=422,
                    detail=f"Invalid value '{s}' for {colname}; allowed: {allowed}",
                )
        return s  # valid literal string
    if isinstance(t, sqltypes.Integer):
        return int(s)
    if isinstance(t, sqltypes.Boolean):
        return s.lower() in {"1", "true", "t", "yes", "y", "on"}
    if isinstance(t, (sqltypes.Float, sqltypes.Numeric, sqltypes.DECIMAL)):
        return float(s)  # Could use Decimal if exact precision is needed
    if isinstance(t, sqltypes.DateTime):
        return datetime.fromisoformat(s.replace("Z", "+00:00")) if "Z" in s else datetime.fromisoformat(s)
    if isinstance(t, sqltypes.Date):
        return date.fromisoformat(s)
    return s  # Strings and other text types


def _alias_lookup(name: str, alias_map: Mapping[str, str] | None) -> str:
    """Return the real column name given an alias, or the name itself if no mapping exists."""
    return alias_map.get(name, name) if alias_map else name


def apply_filters_select(
    stmt: Select,
    sa_model: ModelCls,
    params: Mapping[str, str],
    *,
    alias_map: Mapping[str, str] | None = None,
    reserved_keys: Set[str] = frozenset({"order_by", "limit", "skip", "offset", "page", "size", "tenant_id", "search"}),
) -> Select:
    """Apply WHERE filters to a SQLAlchemy Select statement based on query parameters.

    Supported operators:
      eq, ne, lt, lte, gt, gte, in, notin, like, ilike, isnull
    """
    colmap = _column_map(sa_model)
    conditions: list[BoolClause] = []

    for raw_key, raw_val in _iter_params(params):
        if raw_key in reserved_keys:
            continue

        # Split "field__op" format into field and operator (default: eq)
        if "__" in raw_key:
            field_name, op = raw_key.split("__", 1)
        else:
            field_name, op = raw_key, "eq"

        field_name = _alias_lookup(field_name, alias_map)
        if field_name not in colmap:
            logger.warning(f"Unknown filter field: {field_name}")
            continue

        col = colmap[field_name]

        # Handle multi-value operators
        if op == "in":
            parts = [p for p in raw_val.split(",") if p]
            values = [_coerce_value(p, col) for p in parts]
            conditions.append(cast(_SupportsIn[Coerced], col).in_(values))
            continue

        if op == "notin":
            parts = [p for p in raw_val.split(",") if p]
            values = [_coerce_value(p, col) for p in parts]
            conditions.append(~(cast(_SupportsIn[Coerced], col).in_(values)))
            continue

        # Handle LIKE operators
        if op in {"like", "ilike"} and isinstance(col.type, sqltypes.Enum):
            raise HTTPException(status_code=422, detail=f"Operator '{op}' not supported for enum field '{field_name}'.")
        if op == "ilike":
            conditions.append(cast(_SupportsLike, col).ilike(f"%{raw_val}%"))
            continue

        if op == "like":
            conditions.append(cast(_SupportsLike, col).like(raw_val))
            continue

        # Handle NULL checks
        if op == "isnull":
            flag = raw_val.lower() in {"1", "true", "t", "yes", "y", "on"}
            null_ops = cast(_SupportsNull, col)
            conditions.append(null_ops.is_(None) if flag else null_ops.is_not(None))
            continue

        # Handle basic comparison operators
        val: Coerced = _coerce_value(raw_val, col)
        op_map = _binary_op_map(col)
        fn = op_map.get(op)
        if fn is not None:
            conditions.append(fn(val))

    return stmt.where(*conditions) if conditions else stmt


# TODO: consider removing - not used anywhere
def apply_ordering_select(
    stmt: Select,
    sa_model: ModelCls,
    order_by: str | None,
    *,
    alias_map: Mapping[str, str] | None = None,
) -> Select:
    """Apply ORDER BY clauses to a SQLAlchemy Select statement.

    Syntax:
      -created_at,title   → desc(created_at), asc(title)
      +status             → asc(status)
    """
    if not order_by:
        return stmt

    colmap = _column_map(sa_model)
    terms: list[ColumnElement[Coerced]] = []

    for token in order_by.split(","):
        token = token.strip()
        if not token:
            continue

        direction = "asc"
        if token[0] in {"+", "-"}:
            direction = "desc" if token[0] == "-" else "asc"
            token = token[1:]

        token = _alias_lookup(token, alias_map)
        if token not in colmap:
            continue

        col = colmap[token]
        ord_ops = cast(_SupportsOrder[Coerced], col)
        terms.append(ord_ops.desc() if direction == "desc" else ord_ops.asc())

    return stmt.order_by(*terms) if terms else stmt


# ---- Minimal structural typing for Pydantic v1/v2 model classes ----


@runtime_checkable
class _PydanticV2Field(Protocol):
    @property
    def alias(self) -> str | None: ...


@runtime_checkable
class _PydanticV2ModelClass(Protocol):
    model_fields: Mapping[str, _PydanticV2Field]


@runtime_checkable
class _PydanticV1Field(Protocol):
    alias: str | None


@runtime_checkable
class _PydanticV1ModelClass(Protocol):
    __fields__: Mapping[str, _PydanticV1Field]


# TODO: consider removing - not used anywhere
def make_alias_map(
    pydantic_model: _PydanticV2ModelClass | _PydanticV1ModelClass,
    sa_model: ModelCls,
) -> dict[str, str]:
    """Build {alias_or_name: sqlalchemy_column_name} for Pydantic models.

    Only includes fields that exist on the SQLAlchemy model. Works for both Pydantic v1 and v2 without importing
    pydantic directly.
    """
    if isinstance(pydantic_model, _PydanticV2ModelClass):
        pairs: Iterable[tuple[str, str]] = (
            ((field.alias or name), name) for name, field in pydantic_model.model_fields.items()
        )
    elif isinstance(pydantic_model, _PydanticV1ModelClass):
        pairs = (((field.alias or name), name) for name, field in pydantic_model.__fields__.items())
    else:
        raise TypeError("Unsupported model: expected a Pydantic v1 or v2 model class")

    mapper = cast(Mapper[DeclarativeBase], sa_inspect(sa_model))
    sa_cols = {c.key for c in mapper.columns}

    out: dict[str, str] = {}
    for alias_or_name, name in pairs:
        if name in sa_cols:
            out[alias_or_name] = name
    return out
