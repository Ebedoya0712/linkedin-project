import io
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlmodel import Session, select
from typing import List, Optional
from pypdf import PdfReader
from app.database import get_session
from app.models import BaseCV, User
from app.schemas import BaseCVResponse, TextCVCreate

router = APIRouter(prefix="/cv", tags=["CV"])

def extract_text_from_pdf(file_bytes: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        text = ""
        for page in reader.pages:
            extracted = page.extract_text()
            if extracted:
                text += extracted + "\n"
        return text.strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"No se pudo extraer texto del PDF: {str(e)}")

def get_or_create_default_user(db: Session) -> User:
    # Retorna un usuario por defecto para la app local de un solo usuario
    stmt = select(User).where(User.email == "eliecer.bedoya@jobs.com")
    user = db.exec(stmt).first()
    if not user:
        user = User(email="eliecer.bedoya@jobs.com", name="Eliecer Bedoya")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user

@router.post("/upload", response_model=BaseCVResponse)
async def upload_pdf_cv(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    db: Session = Depends(get_session)
):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solamente se admiten archivos PDF.")
    
    file_bytes = await file.read()
    raw_text = extract_text_from_pdf(file_bytes)
    
    if not raw_text:
        raise HTTPException(status_code=400, detail="El PDF cargado está vacío o no contiene texto digital extraíble.")
    
    user = get_or_create_default_user(db)
    cv_name = name or file.filename
    
    cv = BaseCV(
        user_id=user.id,
        name=cv_name,
        raw_text=raw_text,
        file_url=None # En local se puede guardar el texto plano directamente
    )
    
    db.add(cv)
    db.commit()
    db.refresh(cv)
    return cv

@router.post("/text", response_model=BaseCVResponse)
def create_text_cv(
    payload: TextCVCreate,
    db: Session = Depends(get_session)
):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="El contenido del currículum no puede estar vacío.")
    
    user = get_or_create_default_user(db)
    cv = BaseCV(
        user_id=user.id,
        name=payload.name,
        raw_text=payload.text
    )
    db.add(cv)
    db.commit()
    db.refresh(cv)
    return cv

@router.get("/", response_model=List[BaseCVResponse])
def get_cvs(db: Session = Depends(get_session)):
    stmt = select(BaseCV).order_by(BaseCV.created_at.desc())
    return db.exec(stmt).all()

@router.get("/{cv_id}", response_model=BaseCVResponse)
def get_cv(cv_id: str, db: Session = Depends(get_session)):
    cv = db.get(BaseCV, cv_id)
    if not cv:
        raise HTTPException(status_code=404, detail="CV no encontrado")
    return cv

@router.delete("/{cv_id}")
def delete_cv(cv_id: str, db: Session = Depends(get_session)):
    cv = db.get(BaseCV, cv_id)
    if not cv:
        raise HTTPException(status_code=404, detail="CV no encontrado")
    db.delete(cv)
    db.commit()
    return {"message": "Currículum eliminado correctamente"}
