from sqlmodel import create_engine, SQLModel, Session
from app.config import settings

# Para SQLite necesitamos connect_args={"check_same_thread": False}
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)

def init_db():
    # Importar modelos para asegurarse de que estén registrados en SQLModel.metadata
    from app import models
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session
