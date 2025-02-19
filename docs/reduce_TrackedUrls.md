Yes! A common compromise is to *keep the `TrackedPage` model* behind the scenes (so none of your internal logic around snapshots, metrics, etc. needs to change), but *expose a single “url” field on `Brief` in the API*. Essentially, on reading/writing the `Brief`:

1. **Front-end sees** `brief.url`.
2. **Back-end** finds/creates/updates exactly one `TrackedPage` under that `Brief` with the `main_url = brief.url`.

### High-level Mechanics

- **Database**:
  - Still keep `tracked_pages` (as is).
  - One-to-one relationship: Each `Brief` can have *exactly* one `TrackedPage`.
    - You can enforce it either with a unique constraint or by business logic in your CRUD calls.

- **Brief Model**:
  - You do **not** physically add a `url` column to the `brief` table.
  - Instead, you *expose* `url` as a property or an API field that is derived from the single `TrackedPage`.

- **APIs**:
  - When the front-end sends/gets `brief.url`, the back-end reads/writes the single `TrackedPage`. For example:
    1. **GET** /briefs/\{id\}: If there's one `TrackedPage` linked to that brief, set `brief.url` in the response to `tracked_page.main_url`.
    2. **POST/PUT** /briefs: If the payload includes `url`, then either create or update the single `TrackedPage` for that brief with `main_url = url`.
  - The *rest* of your code (snapshots, metrics, etc.) can continue referencing `tracked_pages`, because from the back-end’s perspective, nothing changed—there’s just always exactly 0 or 1 `tracked_pages` per brief.

### Why This Helps
1. **Minimal API changes** for the front-end: The front-end sees a single `url` field on each `Brief`.
2. **No destructive table drop or migration** needed. `tracked_pages` is still there, but we always keep it in sync with the “url” that the front-end sets on the brief.
3. **Still can store** or retrieve snapshots, metrics, or anything else referencing `TrackedPage`.

### Example Implementation Sketch

**Model** (Python pseudo-code):
```py
class Brief(Base):
    id = Column(Integer, primary_key=True)
    # ... other fields ...
    tracked_pages = relationship("TrackedPage", back_populates="brief", uselist=True)

    @property
    def url(self) -> Optional[str]:
        """Return the first tracked_page's main_url or None if no tracked_page."""
        if self.tracked_pages and len(self.tracked_pages) > 0:
            return self.tracked_pages[0].main_url
        return None

    @url.setter
    def url(self, new_url: str):
        """Set or create the single tracked page for this brief."""
        if not self.tracked_pages:
            # create a new tracked_page
            page = TrackedPage(main_url=new_url, brief=self)
            self.tracked_pages.append(page)
        else:
            # just update the existing one
            self.tracked_pages[0].main_url = new_url
```

**Schema** (for the API):
```py
class BriefBase(BaseModel):
    title: str
    url: Optional[str]  # from the front-end’s perspective

class BriefCreate(BriefBase):
    pass

class BriefUpdate(BriefBase):
    pass

class BriefResponse(BriefBase):
    id: int
    # etc.
```

**CRUD logic**:
- When the front-end calls `POST /briefs` with a JSON body that includes `"url": "..."`, your creation logic does something like:
  ```py
  def create_brief(db: Session, obj_in: BriefCreate):
      db_brief = Brief(title=obj_in.title)
      # ...
      if obj_in.url:
          db_brief.url = obj_in.url  # triggers that property setter
      db.add(db_brief)
      db.commit()
      db.refresh(db_brief)
      return db_brief
  ```
- On reads, you simply return `brief.url` in the response—under the hood it’s reading from the single `TrackedPage`.

### Summary
This way, you **simulate** the single-URL-per-brief concept in the UI but keep your existing `TrackedPage` structure in the back-end. No destructive migrations or major rewriting needed.