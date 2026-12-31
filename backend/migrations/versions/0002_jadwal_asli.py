"""jadwal asli: tambah catatan kelas, buang jadwal contoh

Jadwal contoh dihapus di sini, lalu app.seed (yang jalan setelah migrasi) mengisi jadwal asli.
Tidak ada tabel lain yang merujuk ke classes, jadi akun, paket, pembayaran, dan check-in aman.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("classes", sa.Column("note", sa.String(length=60), nullable=True))
    op.execute("delete from classes")


def downgrade() -> None:
    op.drop_column("classes", "note")
