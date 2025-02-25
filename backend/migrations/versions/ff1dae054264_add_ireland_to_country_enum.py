"""add_ireland_to_country_enum

Revision ID: ff1dae054264
Revises: 18ddd4cd3b2a
Create Date: 2024-02-23 23:45:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'ff1dae054264'
down_revision = '18ddd4cd3b2a'
branch_labels = None
depends_on = None

def upgrade():
    # Create a temporary connection
    conn = op.get_bind()
    
    # Create a new enum type with the updated values
    conn.execute(sa.text("""
        CREATE TYPE countryenum_new AS ENUM (
            'DE', 'CZ', 'AU', 'CH', 'FR', 'US', 'UK', 'ES', 'IT', 'NL', 'PL', 'AT', 'IE'
        )
    """))
    
    # Update the column to use the new enum type
    conn.execute(sa.text("""
        ALTER TABLE brief 
        ALTER COLUMN country TYPE countryenum_new 
        USING UPPER(country::text)::countryenum_new
    """))
    
    # Drop the old enum type
    conn.execute(sa.text("DROP TYPE countryenum"))
    
    # Rename the new enum type to the original name
    conn.execute(sa.text("ALTER TYPE countryenum_new RENAME TO countryenum"))

def downgrade():
    # Note: This downgrade will convert values back to lowercase
    conn = op.get_bind()
    
    # Create a new enum type with the old values
    conn.execute(sa.text("""
        CREATE TYPE countryenum_old AS ENUM (
            'de', 'cz', 'au', 'ch', 'fr', 'us', 'uk', 'es', 'it', 'nl', 'pl', 'at'
        )
    """))
    
    # Update the column to use the old enum type
    conn.execute(sa.text("""
        ALTER TABLE brief 
        ALTER COLUMN country TYPE countryenum_old 
        USING LOWER(country::text)::countryenum_old
    """))
    
    # Drop the new enum type
    conn.execute(sa.text("DROP TYPE countryenum"))
    
    # Rename the old enum type to the original name
    conn.execute(sa.text("ALTER TYPE countryenum_old RENAME TO countryenum"))
