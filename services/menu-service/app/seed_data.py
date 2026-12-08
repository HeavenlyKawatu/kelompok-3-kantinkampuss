"""Data menu awal untuk Kantin Kampus UNSRAT (harga dalam satuan rupiah).

Menu nomor 4 (Ayam Rica-Rica) sengaja dibuat tidak tersedia (available=False)
supaya nanti kita bisa menguji penolakan pesanan 409 MENU_UNAVAILABLE di order-service.
"""

MENUS = [
    {"id": 1, "name": "Ayam Goreng", "category": "makanan", "price": 15000, "available": True},
    {"id": 2, "name": "Ayam Bakar", "category": "makanan", "price": 17000, "available": True},
    {"id": 3, "name": "Ikan Bakar", "category": "makanan", "price": 20000, "available": True},
    {"id": 4, "name": "Ayam Rica-Rica", "category": "makanan", "price": 16000, "available": False},
    {"id": 5, "name": "Nasi Goreng Kampus", "category": "makanan", "price": 14000, "available": True},
    {"id": 6, "name": "Mie Goreng", "category": "makanan", "price": 12000, "available": True},
    {"id": 7, "name": "Tinutuan (Bubur Manado)", "category": "makanan", "price": 12000, "available": True},
    {"id": 8, "name": "Pisang Goroho Goreng", "category": "camilan", "price": 8000, "available": True},
    {"id": 9, "name": "Tahu Isi", "category": "camilan", "price": 5000, "available": True},
    {"id": 10, "name": "Es Teh Manis", "category": "minuman", "price": 5000, "available": True},
    {"id": 11, "name": "Es Jeruk", "category": "minuman", "price": 6000, "available": True},
    {"id": 12, "name": "Air Mineral", "category": "minuman", "price": 4000, "available": True},
]
