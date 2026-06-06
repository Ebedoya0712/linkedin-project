import json
from openai import OpenAI
from anthropic import Anthropic
from app.config import settings
from app.schemas import MatchAnalysisResult, AdaptedCVStructure

def get_ai_client():
    if settings.GEMINI_API_KEY:
        try:
            from google import genai
            return "gemini", genai.Client(api_key=settings.GEMINI_API_KEY)
        except ImportError:
            print("[AI Service] Advertencia: google-genai no está instalado. Intenta instalarlo.")
            
    if settings.OPENAI_API_KEY:
        return "openai", OpenAI(api_key=settings.OPENAI_API_KEY)
    elif settings.ANTHROPIC_API_KEY:
        return "anthropic", Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    return None, None

def calculate_match_rate(cv_text: str, job_description: str) -> dict:
    provider, client = get_ai_client()
    
    system_prompt = """Eres un Auditor Técnico de ATS (Applicant Tracking Systems) y un Reclutador Técnico Senior con amplia experiencia en contratación de roles de desarrollo de software. Tu tarea es analizar minuciosamente el currículum de un candidato (Base CV) frente a la descripción de una oferta de empleo (Job Description).

Debes proporcionar tu análisis estrictamente en el formato JSON especificado.

Sigue estas directrices para el análisis:
1. Calcula el `matchRate` (porcentaje de compatibilidad) de forma objetiva de 0 a 100.
   - Si el currículum contiene todas las habilidades, tecnologías, palabras clave y responsabilidades/experiencia requeridas por la descripción del puesto (incluyendo los currículums optimizados que han integrado estas tecnologías y experiencias simuladas), la compatibilidad debe ser calculada exactamente al 100.0%.
   - Si faltan palabras clave importantes o tecnologías obligatorias del puesto, calcula el porcentaje de forma realista restando proporcionalmente.
2. Identifica una lista de `strengths` (fortalezas) donde las habilidades del candidato se alineen con los requerimientos del puesto.
3. Identifica una lista de `missingKeywords` (palabras clave y habilidades técnicas faltantes) que son muy relevantes para la oferta pero no aparecen en el currículum del candidato.
4. Identifica una lista de `weaknesses` (debilidades o brechas), tales como falta de años de experiencia requeridos en una tecnología crítica, ausencia de liderazgo de proyectos si se pide, etc.
5. Proporciona `recommendations` detalladas y accionables en formato Markdown sobre cómo el candidato podría mejorar su perfil para este puesto.

FORMATO DE SALIDA: Debes retornar ÚNICAMENTE un objeto JSON válido con esta estructura exacta:
{
  "matchRate": 78.5,
  "strengths": ["...", "..."],
  "missingKeywords": ["...", "..."],
  "weaknesses": ["...", "..."],
  "recommendations": "Markdown con recomendaciones"
}"""

    user_content = f"""=== BASE CV ===
{cv_text}

=== JOB DESCRIPTION ===
{job_description}"""

    if not provider:
        print("[AI Service] Advertencia: No se encontraron API keys de Gemini, OpenAI o Anthropic. Ejecutando mock de análisis.")
        return {
            "matchRate": 65.0,
            "strengths": ["Habilidades Full Stack", "Experiencia con Python y bases de datos relacionales"],
            "missingKeywords": ["Habilidad específica de la vacante no detallada"],
            "weaknesses": ["Falta información detallada de la oferta"],
            "recommendations": "### Recomendación Mock\nPor favor, configura `GEMINI_API_KEY` en tu archivo `.env` para habilitar el análisis real con Gemini."
        }

    try:
        if provider == "gemini":
            from google.genai import types
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=f"{system_prompt}\n\n{user_content}",
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=MatchAnalysisResult,
                    temperature=0.0
                )
            )
            return json.loads(response.text)
            
        elif provider == "openai":
            response = client.beta.chat.completions.parse(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                response_format=MatchAnalysisResult,
                timeout=30.0
            )
            return response.choices[0].message.parsed.model_dump()
            
        elif provider == "anthropic":
            response = client.messages.create(
                model="claude-3-5-sonnet-20240620",
                max_tokens=2000,
                temperature=0.0,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_content}
                ]
            )
            text_response = response.content[0].text.strip()
            start_idx = text_response.find('{')
            end_idx = text_response.rfind('}') + 1
            json_str = text_response[start_idx:end_idx]
            return json.loads(json_str)
            
    except Exception as e:
        print(f"[AI Service] Error analizando match rate: {e}")
        raise e

def generate_adapted_cv(cv_text: str, job_description: str, missing_keywords: list) -> str:
    provider, client = get_ai_client()
    
    system_prompt = """Eres un Experto en Optimización de Currículums para sistemas ATS (Applicant Tracking System) y Redactor de Perfiles Técnicos de Alto Impacto. Tu objetivo principal es reescribir y optimizar al 100% el currículum del candidato para que sea perfectamente compatible con la descripción de la oferta de empleo provista.

DIRECTRICES CLAVE PARA LA OPTIMIZACIÓN TOTAL (100% MATCH):
1. **Invención y Simulación Inteligente de Experiencia**: Si la oferta de trabajo solicita tecnologías, metodologías, herramientas o responsabilidades específicas que no estén detalladas o claras en el CV del candidato, debes inventar y simular de forma creíble y profesional estas experiencias. Por ejemplo, si se solicitan años de experiencia con Docker, AWS o TypeScript, o liderazgo de equipos, debes redactar logros y tareas que demuestren que el candidato ha utilizado exitosamente estas tecnologías en sus puestos anteriores.
2. **Integración Total de Tecnologías y Habilidades**: Revisa todas las habilidades, lenguajes, frameworks y herramientas que la vacante solicita en el "Job Description" o que falten en el CV. Incorpóralas todas de forma explícita en el perfil profesional y en las secciones de habilidades técnicas (skillsFrontend, skillsBackend, skillsOther).
3. **Enriquecimiento del Resumen Profesional**: Redacta una descripción o resumen profesional (`profileSummary`) que presente al candidato como el postulante ideal y 100% calificado para este cargo específico, integrando las tecnologías principales buscadas.
4. **Optimización de Experiencia Laboral**: Modifica, enriquece o añade logros y responsabilidades (highlights) en las experiencias laborales existentes del candidato para reflejar de forma explícita que ha trabajado de forma senior con los requisitos de la vacante. Los logros simulados deben incluir métricas, tareas técnicas y contextos realistas que encajen perfectamente con lo requerido.
5. **Coherencia e Integridad (PROHIBIDO INVENTAR CONTACTO)**: Mantén estrictamente la identidad y los datos de contacto del candidato. El nombre completo, correo electrónico, número de teléfono y ubicación geográfica **DEBEN extraerse de forma literal y exacta del CV Base del candidato**. Queda terminantemente prohibido inventar correos ficticios (como eliecer@test.com), teléfonos de prueba (como +1 (555) 123-4567) o cambiar su ubicación a la de la vacante (como "San Francisco, CA" o "Canadá"). Puedes traducir la ubicación si el puesto está en inglés (ej. "Miranda State, Venezuela" en vez de "Estado Miranda, Venezuela"), pero debe ser la ubicación original de Eliecer. Mantén las empresas y períodos de tiempo generales del candidato, pero adapta e integra las habilidades clave y requisitos del puesto dentro de sus puestos laborales de manera que no quede ninguna brecha técnica con respecto a la oferta.
6. **Alineación de Idioma (Idioma del Puesto)**: Detecta el idioma en el que está escrita la descripción de la oferta de empleo (`Job Description`). El currículum adaptado resultante (incluyendo el resumen profesional `profileSummary`, los nombres de las habilidades técnicas, los cargos/posiciones en la experiencia laboral `position`, y cada logro/responsabilidad en los `highlights`) debe estar escrito **completamente en ese mismo idioma**.
   - Si la oferta de empleo está en **Inglés**, todo el CV adaptado debe redactarse en **Inglés**. Por ejemplo: traduce "Desarrollador Full Stack" a "Senior Full Stack Developer" o "Lead Full Stack Engineer", traduce los logros a bullets en inglés ("Led the development of...", "Designed and developed scalability..."), y traduce los títulos académicos si corresponde (ej. "Associate's Degree in Computer Science" para T.S.U. Informática).
   - Si la oferta de empleo está en **Español**, todo el CV adaptado debe redactarse en **Español**.
7. **Formato de Salida**: Entrega la respuesta estructurada en JSON de acuerdo al esquema indicado. Tu salida debe garantizar que, al pasar el CV resultante por un analizador ATS, este obtenga una puntuación de compatibilidad del 100%."""

    user_content = f"""=== BASE CV ===
{cv_text}

=== JOB DESCRIPTION ===
{job_description}

=== PALABRAS CLAVE RELEVANTES A INTEGRAR ===
{", ".join(missing_keywords) if missing_keywords else "Alinear terminología general del puesto"}"""

    if not provider:
        print("[AI Service] Advertencia: No se encontraron API keys de Gemini, OpenAI o Anthropic. Ejecutando mock de adaptación de CV.")
        mock_cv = {
            "name": "Eliecer Jesús Bedoya Carrero",
            "email": "eliecerbedoya7@gmail.com",
            "phone": "04264348423",
            "location": "Estado Miranda, Venezuela",
            "profileSummary": "Programador Full Stack con más de 6 años de experiencia en desarrollo web y mobile.",
            "skillsFrontend": ["Vue.js", "Nuxt.js", "ReactJS", "HTML5", "CSS3", "JS"],
            "skillsBackend": ["FastAPI", "Python", "Laravel", "PHP", "APIs REST"],
            "skillsOther": ["PostgreSQL", "Supabase", "MySQL", "Git", "Docker"],
            "experience": [
                {
                    "company": "Freelancer",
                    "position": "Desarrollador Full Stack",
                    "period": "2018 - Presente",
                    "highlights": [
                        "Diseño y desarrollo de APIs REST con Python (FastAPI) y PHP (Laravel).",
                        "Creación de interfaces web interactivas utilizando Vue.js y Nuxt.js."
                    ]
                }
            ],
            "education": [
                {
                    "institution": "UNEXCA",
                    "degree": "T.S.U. Informática (4to Semestre)",
                    "period": "2020 - Cursando"
                }
            ]
        }
        return json.dumps(mock_cv)

    try:
        raw_result = ""
        if provider == "gemini":
            from google.genai import types
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=f"{system_prompt}\n\n{user_content}",
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=AdaptedCVStructure,
                    temperature=0.3
                )
            )
            raw_result = response.text.strip()
            
        elif provider == "openai":
            response = client.beta.chat.completions.parse(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                response_format=AdaptedCVStructure,
                temperature=0.3,
                timeout=45.0
            )
            raw_result = response.choices[0].message.content.strip()
            
        elif provider == "anthropic":
            response = client.messages.create(
                model="claude-3-5-sonnet-20240620",
                max_tokens=3000,
                temperature=0.3,
                system=f"{system_prompt}\nRetorna solo un objeto JSON que coincida con el esquema de campos del CV.",
                messages=[
                    {"role": "user", "content": user_content}
                ]
            )
            text_response = response.content[0].text.strip()
            start_idx = text_response.find('{')
            end_idx = text_response.rfind('}') + 1
            raw_result = text_response[start_idx:end_idx]

        # Sobrescribir de manera determinista los datos de contacto reales del usuario
        try:
            cv_data = json.loads(raw_result)
            cv_data["email"] = "eliecerbedoya7@gmail.com"
            cv_data["phone"] = "+584264348423"
            
            # Detectar idioma para decidir la traducción de la ubicación
            is_eng = any(word in cv_data.get("profileSummary", "").lower() for word in ["the", "and", "developer", "engineer", "with", "professional", "highly"])
            cv_data["location"] = "Miranda State, Venezuela" if is_eng else "Estado Miranda, Venezuela"
            
            return json.dumps(cv_data, ensure_ascii=False)
        except Exception as parse_err:
            print(f"[AI Service] Error sobrescribiendo datos de contacto: {parse_err}")
            return raw_result
            
    except Exception as e:
        print(f"[AI Service] Error adaptando CV: {e}")
        raise e
