from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


def get_engine(db_path: str = "rental_screener.db"):
    return create_engine(f"sqlite:///{db_path}")


def init_db(db_path: str = "rental_screener.db"):
    import rental_screener.models  # noqa: F401
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    return engine
