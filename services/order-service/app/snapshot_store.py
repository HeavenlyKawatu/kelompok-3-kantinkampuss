"""Penyimpanan snapshot data menu terakhir di tabel SQLite `menu_snapshot`."""

from sqlalchemy.orm import Session, sessionmaker

from app.clients.menu_client import MenuItem
from app.models import MenuSnapshot


class SnapshotStore:
    """Menyimpan dan membaca data cadangan menu dengan transaksi pendek.

    Transaksi dibuat singkat dan terpisah agar tidak mengunci file SQLite
    saat aplikasi sedang menunggu panggilan jaringan ke menu-service (`await`).
    """

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def save(self, menu: MenuItem, fetched_at: float) -> None:
        """Simpan atau perbarui data cadangan untuk satu menu."""
        with self._sessions.begin() as session:
            # merge otomatis melakukan INSERT jika belum ada, atau UPDATE jika sudah ada.
            session.merge(
                MenuSnapshot(
                    menu_id=menu.id,
                    name=menu.name,
                    category=menu.category,
                    price=menu.price,
                    available=menu.available,
                    fetched_at=fetched_at,
                )
            )

    def get(self, menu_id: int) -> tuple[MenuItem, float] | None:
        """Ambil data cadangan menu beserta waktu penyimpanannya, atau None bila tidak ada."""
        with self._sessions() as session:
            row = session.get(MenuSnapshot, menu_id)
            if row is None:
                return None
            menu = MenuItem(
                id=row.menu_id,
                name=row.name,
                category=row.category,
                price=row.price,
                available=row.available,
            )
            return menu, row.fetched_at

    def delete(self, menu_id: int) -> None:
        """Hapus data cadangan menu jika menu tersebut sudah dihapus di menu-service."""
        with self._sessions.begin() as session:
            row = session.get(MenuSnapshot, menu_id)
            if row is not None:
                session.delete(row)
