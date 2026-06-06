import os
import sys
import asyncio

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import init_db, engine
from app.models import User, BaseCV
from sqlmodel import Session, select
from app.routes import jobs, cv, analysis

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend API para optimizar la búsqueda de empleo con scraping y análisis de IA.",
    version="1.0.0"
)

# Configuración de CORS para el Dashboard de Vue
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Para entornos locales de desarrollo, permitir todo.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def seed_default_cv():
    """
    Carga el CV base de Eliecer automáticamente en el primer inicio si encuentra el archivo txt.
    """
    with Session(engine) as session:
        # Verificar si ya existe algún CV registrado
        if session.exec(select(BaseCV)).first():
            return
            
        # Crear usuario si no existe
        user = session.exec(select(User).where(User.email == "eliecer.bedoya@jobs.com")).first()
        if not user:
            user = User(email="eliecer.bedoya@jobs.com", name="Eliecer Bedoya")
            session.add(user)
            session.commit()
            session.refresh(user)
            
        # Intentar cargar default_cv.txt del directorio raíz
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cv_path = os.path.join(parent_dir, "default_cv.txt")
        if not os.path.exists(cv_path):
            # Probar en un directorio superior (raíz del workspace)
            cv_path = os.path.join(os.path.dirname(parent_dir), "default_cv.txt")
            
        if os.path.exists(cv_path):
            try:
                with open(cv_path, "r", encoding="utf-8") as f:
                    cv_content = f.read()
                
                default_cv = BaseCV(
                    user_id=user.id,
                    name="CV Eliecer Bedoya (Base)",
                    raw_text=cv_content
                )
                session.add(default_cv)
                session.commit()
                print(f"[Database Seed] CV base autocargado correctamente desde: {cv_path}")
            except Exception as e:
                print(f"[Database Seed] Error leyendo el CV por defecto: {e}")

@app.on_event("startup")
def on_startup():
    print("[Startup] Inicializando Base de Datos...")
    init_db()
    print("[Startup] Ejecutando Seeding de datos...")
    seed_default_cv()
    print("[Startup] Servidor de backend listo.")

# Incluir rutas de API
app.include_router(jobs.router, prefix="/api")
app.include_router(cv.router, prefix="/api")
app.include_router(analysis.router, prefix="/api")

@app.get("/")
def read_root():
    return {
        "project": settings.PROJECT_NAME,
        "status": "online",
        "docs_url": "/docs"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.PORT, reload=True)
