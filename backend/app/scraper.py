import time
import re
from datetime import datetime, timedelta
from urllib.parse import quote
from playwright.sync_api import sync_playwright

def parse_relative_date(relative_date_text: str) -> datetime:
    now = datetime.utcnow()
    text = relative_date_text.lower()
    
    match = re.search(r'\d+', text)
    if not match:
        return now
    
    amount = int(match.group(0))
    if 'segundo' in text or 'second' in text or 'justo' in text or 'active' in text:
        return now
    elif 'minuto' in text or 'minute' in text:
        return now - timedelta(minutes=amount)
    elif 'hora' in text or 'hour' in text:
        return now - timedelta(hours=amount)
    elif 'día' in text or 'day' in text or 'dia' in text:
        return now - timedelta(days=amount)
    elif 'semana' in text or 'week' in text:
        return now - timedelta(weeks=amount)
    elif 'mes' in text or 'month' in text:
        return now - timedelta(days=amount * 30)
    return now

def scrape_all_jobs(position: str, location: str, time_range: str = 'r604800', technology: str = '', modality: str = 'Cualquiera', sources: str = 'linkedin,indeed,remoteok'):
    results = []
    
    if technology:
        position = f"{position} {technology}"
            
    sources_list = [s.strip().lower() for s in sources.split(',')]
    
    # Domain Mapping
    domain_map = {
        "España": {"li": "es.linkedin.com", "in": "es.indeed.com"},
        "México": {"li": "mx.linkedin.com", "in": "mx.indeed.com"},
        "Colombia": {"li": "co.linkedin.com", "in": "co.indeed.com"},
        "Argentina": {"li": "ar.linkedin.com", "in": "ar.indeed.com"},
        "Chile": {"li": "cl.linkedin.com", "in": "cl.indeed.com"},
        "Perú": {"li": "pe.linkedin.com", "in": "pe.indeed.com"},
        "LATAM": {"li": "www.linkedin.com", "in": "www.indeed.com"}
    }
    
    country_domains = domain_map.get(location, {"li": "www.linkedin.com", "in": "www.indeed.com"})
    
    # LinkedIn Modality Mapping
    li_modality_param = ""
    if modality == "Remoto":
        li_modality_param = "&f_WT=2"
    elif modality == "Híbrido":
        li_modality_param = "&f_WT=3"
    elif modality == "Presencial":
        li_modality_param = "&f_WT=1"
        
    # Indeed Modality Keyword
    indeed_loc = location
    indeed_pos = position
    if modality == "Remoto":
        indeed_loc = "Remoto"
        # Remoteok only applies for remote
    elif modality == "Híbrido":
        indeed_pos += " Híbrido"
    elif modality == "Presencial":
        indeed_pos += " Presencial"

    yield {'type': 'info', 'message': "Iniciando navegador Playwright en modo oculto..."}
    
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-gpu", "--disable-dev-shm-usage", "--no-sandbox", "--disable-setuid-sandbox"]
            )
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800},
                extra_http_headers={"Accept-Language": "es-ES,es;q=0.9,en;q=0.8"}
            )
            
            # --- 1. SCRAPING LINKEDIN ---
            if 'linkedin' in sources_list:
                linkedin_url = f"https://{country_domains['li']}/jobs/search?keywords={quote(position)}&location={quote(location)}&f_TPR={time_range}{li_modality_param}"
                yield {'type': 'info', 'message': f"[LinkedIn] Accediendo a {country_domains['li']}..."}
                
                page = context.new_page()
                try:
                    page.goto(linkedin_url, wait_until="domcontentloaded", timeout=25000)
                    time.sleep(2)
                    
                    try:
                        page.wait_for_selector(".jobs-search__results-list", timeout=8000)
                        yield {'type': 'info', 'message': "[LinkedIn] Lista cargada. Desplazando página para cargar más..."}
                        
                        # Scroll para cargar ofertas
                        for i in range(2):
                            page.evaluate("window.scrollTo(0, document.body.scrollHeight);")
                            time.sleep(1.0)
                            
                        cards = page.query_selector_all(".jobs-search__results-list > li")
                        yield {'type': 'info', 'message': f"[LinkedIn] Encontradas {len(cards)} ofertas preliminares."}
                        
                        # Limitar a las primeras 8 para evitar rate limit
                        cards_to_process = cards[:8]
                        
                        for idx, card in enumerate(cards_to_process):
                            try:
                                title_el = card.query_selector(".base-search-card__title")
                                company_el = card.query_selector(".base-search-card__subtitle")
                                location_el = card.query_selector(".job-search-card__location")
                                date_el = card.query_selector("time")
                                link_el = card.query_selector(".base-card__full-link")
                                
                                if not title_el or not link_el:
                                    continue
                                    
                                title = title_el.inner_text().strip()
                                company = company_el.inner_text().strip() if company_el else "Desconocida"
                                loc = location_el.inner_text().strip() if location_el else "Remote"
                                rel_date = date_el.inner_text().strip() if date_el else "Reciente"
                                url = link_el.get_attribute("href").split("?")[0]
                                
                                yield {'type': 'info', 'message': f"[LinkedIn] Encontrado: '{title}' en {company}. Obteniendo detalles..."}
                                
                                # Cargar página de detalles
                                detail_page = context.new_page()
                                description = "No se pudo extraer la descripción."
                                try:
                                    detail_page.goto(url, wait_until="domcontentloaded", timeout=15000)
                                    desc_sel = ".show-more-less-html__markup"
                                    detail_page.wait_for_selector(desc_sel, timeout=5000)
                                    description = detail_page.evaluate(f"() => document.querySelector('{desc_sel}').innerText.trim()")
                                except Exception:
                                    try:
                                        fallback_sel = ".description__text"
                                        detail_page.wait_for_selector(fallback_sel, timeout=3000)
                                        description = detail_page.evaluate(f"() => document.querySelector('{fallback_sel}').innerText.trim()")
                                    except Exception:
                                        pass
                                finally:
                                    detail_page.close()
                                    
                                if len(description) > 50:
                                    job_data = {
                                        "title": title,
                                        "company": company,
                                        "location": loc,
                                        "url": url,
                                        "published_at": parse_relative_date(rel_date),
                                        "description": description,
                                        "source": "LINKEDIN"
                                    }
                                    results.append(job_data)
                                    yield {'type': 'job-found', 'message': f"Oferta extraída con éxito: {title}", 'job': job_data}
                                
                                time.sleep(1.5)
                            except Exception as card_err:
                                yield {'type': 'warning', 'message': f"[LinkedIn] Error en tarjeta {idx}: {card_err}"}
                    except Exception as list_err:
                        yield {'type': 'warning', 'message': f"[LinkedIn] No se encontró la lista de empleos pública."}
                except Exception as page_err:
                    yield {'type': 'warning', 'message': f"[LinkedIn] Error cargando página de búsqueda: {page_err}"}
                finally:
                    page.close()

            # --- 2. SCRAPING INDEED ---
            if 'indeed' in sources_list:
                yield {'type': 'info', 'message': f"[Indeed] Accediendo a {country_domains['in']}..."}
                indeed_url = f"https://{country_domains['in']}/jobs?q={quote(indeed_pos)}&l={quote(indeed_loc)}"
                
                page = context.new_page()
                try:
                    page.goto(indeed_url, wait_until="domcontentloaded", timeout=15000)
                    time.sleep(2)
                    
                    page_title = page.title()
                    if "hCaptcha" in page_title or "Cloudflare" in page_title or "Just a moment" in page_title:
                        yield {'type': 'warning', 'message': "[Indeed] Detectado bloqueo anti-bot (Cloudflare/DDoS). Omitiendo Indeed para proteger la IP."}
                    else:
                        cards = page.query_selector_all(".job_seen_beacon")
                        yield {'type': 'info', 'message': f"[Indeed] Encontradas {len(cards)} ofertas preliminares."}
                except Exception as indeed_err:
                    yield {'type': 'warning', 'message': f"[Indeed] Error: {indeed_err}"}
                finally:
                    page.close()

            # --- 3. SCRAPING REMOTEOK ---
            if 'remoteok' in sources_list and (modality == "Remoto" or modality == "Cualquiera"):
                yield {'type': 'info', 'message': "[RemoteOK] Accediendo a RemoteOK..."}
                # RemoteOK has everything in english mostly, but we search using our spanish term
                remoteok_url = f"https://remoteok.com/remote-jobs?q={quote(position)}"
                
                page = context.new_page()
                try:
                    page.goto(remoteok_url, wait_until="domcontentloaded", timeout=20000)
                    time.sleep(2)
                    
                    cards = page.query_selector_all("tr.job")
                    yield {'type': 'info', 'message': f"[RemoteOK] Encontradas {len(cards)} ofertas preliminares."}
                    
                    cards_to_process = cards[:8]
                    for idx, card in enumerate(cards_to_process):
                        try:
                            title_el = card.query_selector("h2[itemprop='title']")
                            company_el = card.query_selector("h3[itemprop='name']")
                            location_els = card.query_selector_all(".location")
                            url_data = card.get_attribute("data-url")
                            date_el = card.query_selector("time")
                            
                            if not title_el or not url_data:
                                continue
                                
                            title = title_el.inner_text().strip()
                            company = company_el.inner_text().strip() if company_el else "Desconocida"
                            loc = " ".join([l.inner_text().strip() for l in location_els]) if location_els else "Remote"
                            rel_date = date_el.inner_text().strip() if date_el else "Reciente"
                            url = "https://remoteok.com" + url_data
                            
                            yield {'type': 'info', 'message': f"[RemoteOK] Encontrado: '{title}' en {company}."}
                            
                            job_data = {
                                "title": title,
                                "company": company,
                                "location": loc,
                                "url": url,
                                "published_at": parse_relative_date(rel_date),
                                "description": "Para ver la descripción completa, visita el enlace original en RemoteOK.",
                                "source": "REMOTE_OK"
                            }
                            results.append(job_data)
                            yield {'type': 'job-found', 'message': f"Oferta extraída con éxito: {title}", 'job': job_data}
                            
                            time.sleep(0.5)
                        except Exception as card_err:
                            yield {'type': 'warning', 'message': f"[RemoteOK] Error en tarjeta {idx}: {card_err}"}
                except Exception as ro_err:
                    yield {'type': 'warning', 'message': f"[RemoteOK] Error: {ro_err}"}
                finally:
                    page.close()

        except Exception as global_err:
            yield {'type': 'error', 'message': f"Error general de Playwright: {global_err}"}
        finally:
            if 'browser' in locals():
                browser.close()

    yield {'type': 'complete', 'message': f"Búsqueda finalizada. Total extraídas: {len(results)} ofertas."}
