import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass



#   export DATABASE_URL=sqlite:///./notification.db
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:////data/notification.db")

# check_same_thread=False: DB juga diakses dari thread terpisah oleh consumer.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as db:
        yield db
