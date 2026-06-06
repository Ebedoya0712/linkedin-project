<script setup>
import { ref, onMounted, computed, onUnmounted, nextTick } from 'vue';

const API_BASE = 'http://localhost:8000/api';

// Estados reactivos
const jobs = ref([]);
const cvs = ref([]);
const activeCvId = ref('');
const selectedJobId = ref(null);

// Inputs
const searchPosition = ref('Desarrollador Fullstack');
const searchTechnology = ref('Python');
const searchLocation = ref('España');
const searchModality = ref('Remoto'); // Remoto, Híbrido, Presencial, Cualquiera
const searchTimeRange = ref('r259200'); // Últimos 3 días (259200 segundos)
const sources = ref({ linkedin: true, indeed: true, remoteok: true });

// Consola de Depuración en Tiempo Real
const isScraping = ref(false);
const logs = ref([{ type: 'system', message: '[Sistema] Listo para iniciar scraping.' }]);
const foundCount = ref(0);

// Filtro de ofertas
const activeTab = ref('PENDIENTE'); // PENDIENTE o APLICADO

async function clearConsole() {
  if (!confirm('¿Seguro que deseas limpiar las búsquedas? Esto eliminará de la base de datos todas las ofertas "Nuevas / Pendientes".')) return;
  
  try {
    const res = await fetch(`${API_BASE}/jobs/clear/pending`, { method: 'DELETE' });
    if (res.ok) {
      logs.value = [{ type: 'system', message: '[Sistema] Búsquedas limpiadas y eliminadas.' }];
      foundCount.value = 0;
      jobs.value = jobs.value.filter(j => j.status !== 'PENDIENTE');
      
      if (selectedJobId.value && !jobs.value.find(j => j.id === selectedJobId.value)) {
        selectedJobId.value = null;
        activeAnalysis.value = null;
        activeAdaptedCv.value = null;
        currentStep.value = 1;
      }
    }
  } catch (err) {
    console.error('Error al limpiar búsquedas:', err);
  }
}

// Paso actual activo (para guiar al usuario por pasos)
const currentStep = ref(1);

// Carga e IA
const isAnalyzing = ref(false);
const isAdapting = ref(false);
const activeAnalysis = ref(null);
const activeAdaptedCv = ref(null);
const apiError = ref('');
const photoBase64 = ref('');

function onPhotoSelected(event) {
  const file = event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => {
    photoBase64.value = e.target.result;
  };
  reader.readAsDataURL(file);
}

// Estructura del CV editable en el Creador de CV
const editableCv = ref({
  name: '',
  email: '',
  phone: '',
  location: '',
  profileSummary: '',
  skillsFrontend: [],
  skillsBackend: [],
  skillsOther: [],
  experience: [],
  education: []
});

// Modales y formularios de CV
const showAddCvModal = ref(false);
const cvModalTab = ref('upload'); // 'upload' o 'text'
const customCvName = ref('');
const customCvText = ref('');
const uploadFile = ref(null);

// Referencia para scroll automático de consola
const consoleLogsContainer = ref(null);

// Obtener ofertas de trabajo de la DB
async function fetchJobs() {
  try {
    const response = await fetch(`${API_BASE}/jobs/`);
    if (!response.ok) throw new Error('Error al obtener las ofertas de empleo');
    const data = await response.json();
    jobs.value = data;
  } catch (err) {
    console.error(err);
    apiError.value = 'No se pudo conectar con el servidor backend (FastAPI).';
  }
}

// Obtener currículums
async function fetchCvs() {
  try {
    const response = await fetch(`${API_BASE}/cv/`);
    if (!response.ok) throw new Error('Error al obtener los CVs');
    const data = await response.json();
    cvs.value = data;
    if (data.length > 0 && !activeCvId.value) {
      activeCvId.value = data[0].id;
    }
  } catch (err) {
    console.error(err);
  }
}

// Iniciar scraping por Server-Sent Events (SSE) para logs en tiempo real
let eventSource = null;

function startScrape() {
  if (isScraping.value) return;
  
  isScraping.value = true;
  logs.value = [{ type: 'system', message: '[Sistema] Conectando con el scraper...' }];
  foundCount.value = 0;
  apiError.value = '';
  
  const queryParams = new URLSearchParams({
    position: searchPosition.value,
    location: searchLocation.value,
    time_range: searchTimeRange.value,
    technology: searchTechnology.value,
    modality: searchModality.value,
    sources: Object.entries(sources.value).filter(([_, v]) => v).map(([k]) => k).join(',')
  });
  
  eventSource = new EventSource(`${API_BASE}/jobs/scrape/stream?${queryParams.toString()}`);
  
  eventSource.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      
      if (data.type === 'info' || data.type === 'warning' || data.type === 'error') {
        logs.value.push({ type: data.type, message: data.message });
        
        // Auto-scroll de la consola
        nextTick(() => {
          if (consoleLogsContainer.value) {
            consoleLogsContainer.value.scrollTop = consoleLogsContainer.value.scrollHeight;
          }
        });
      } else if (data.type === 'job-found') {
        foundCount.value++;
        logs.value.push({ type: 'success', message: `[Extraído] ${data.message}` });
        
        // Añadir el job a la lista local
        const index = jobs.value.findIndex(j => j.url === data.job.url);
        if (index === -1) {
          jobs.value.unshift(data.job);
        } else {
          jobs.value[index] = data.job;
        }
      } else if (data.type === 'complete') {
        logs.value.push({ type: 'system', message: `[Sistema] Búsqueda finalizada. Encontradas ${foundCount.value} ofertas.` });
        isScraping.value = false;
        eventSource.close();
      }
    } catch (e) {
      console.error("Error procesando evento SSE:", e);
    }
  };
  
  eventSource.onerror = (err) => {
    console.error("Error en conexión SSE:", err);
    logs.value.push({ type: 'error', message: '[Error] Conexión cerrada inesperadamente o error en Windows asyncio.' });
    isScraping.value = false;
    if (eventSource) eventSource.close();
  };
}

// Seleccionar oferta y pasar al paso 2
async function selectJob(jobId) {
  selectedJobId.value = jobId;
  activeAnalysis.value = null;
  activeAdaptedCv.value = null;
  currentStep.value = 2; // Pasar automáticamente al Paso 2
  
  if (!activeCvId.value) return;
  
  // Cargar análisis previo
  try {
    const res = await fetch(`${API_BASE}/analysis/match/${jobId}/${activeCvId.value}`);
    if (res.ok) {
      activeAnalysis.value = await res.json();
    }
  } catch (e) {
    console.log("Sin análisis previo.");
  }
  
  // Cargar CV adaptado previo
  try {
    const res = await fetch(`${API_BASE}/analysis/adapt/${jobId}/${activeCvId.value}`);
    if (res.ok) {
      const data = await res.json();
      activeAdaptedCv.value = data;
      parseCvDataToForm(data.adapted_content);
    }
  } catch (e) {
    console.log("Sin CV adaptado previo.");
  }
}

// Analizar compatibilidad con IA (Paso 2)
async function runMatchAnalysis() {
  if (!selectedJobId.value || !activeCvId.value) return;
  isAnalyzing.value = true;
  apiError.value = '';
  try {
    const response = await fetch(`${API_BASE}/analysis/match?job_offer_id=${selectedJobId.value}&base_cv_id=${activeCvId.value}`, {
      method: 'POST'
    });
    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || 'Error al calcular compatibilidad. Verifica tu API Key o conexión.');
    }
    const data = await response.json();
    activeAnalysis.value = data;
  } catch (err) {
    apiError.value = err.message || 'Error al calcular compatibilidad.';
  } finally {
    isAnalyzing.value = false;
  }
}

// Cargar el JSON adaptado en la estructura del formulario editable
function parseCvDataToForm(jsonStr) {
  try {
    const data = JSON.parse(jsonStr);
    editableCv.value = {
      name: data.name || '',
      email: data.email || '',
      phone: data.phone || '',
      location: data.location || '',
      profileSummary: data.profileSummary || '',
      skillsFrontend: data.skillsFrontend || [],
      skillsBackend: data.skillsBackend || [],
      skillsOther: data.skillsOther || [],
      experience: data.experience || [],
      education: data.education || []
    };
  } catch (e) {
    console.error("Error al parsear el currículum JSON adaptado:", e);
  }
}

// Generar CV optimizado (Paso 3)
async function runCvAdaptation() {
  if (!selectedJobId.value || !activeCvId.value) return;
  isAdapting.value = true;
  apiError.value = '';
  try {
    const response = await fetch(`${API_BASE}/analysis/adapt?job_offer_id=${selectedJobId.value}&base_cv_id=${activeCvId.value}`, {
      method: 'POST'
    });
    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || 'Error al adaptar tu currículum.');
    }
    const data = await response.json();
    activeAdaptedCv.value = data;
    
    // Cargar datos en el formulario editable
    parseCvDataToForm(data.adapted_content);
    currentStep.value = 3; // Pasar automáticamente al Paso 3
  } catch (err) {
    apiError.value = err.message || 'Error al adaptar tu currículum.';
  } finally {
    isAdapting.value = false;
  }
}

// Serializar los campos del creador de CV a texto plano y guardarlo como nuevo CV para re-analizarlo
async function saveAndReanalyzeCv() {
  if (!selectedJob.value) return;
  
  const cv = editableCv.value;
  let text = `Nombre: ${cv.name}\nEmail: ${cv.email}\nTeléfono: ${cv.phone}\nUbicación: ${cv.location}\n\n`;
  text += `Perfil Profesional:\n${cv.profileSummary}\n\n`;
  text += `Habilidades:\n`;
  if (cv.skillsFrontend.length) text += `- Frontend: ${cv.skillsFrontend.join(', ')}\n`;
  if (cv.skillsBackend.length) text += `- Backend: ${cv.skillsBackend.join(', ')}\n`;
  if (cv.skillsOther.length) text += `- Otras: ${cv.skillsOther.join(', ')}\n`;
  text += `\nExperiencia Laboral:\n`;
  cv.experience.forEach(exp => {
    text += `* ${exp.position} en ${exp.company} (${exp.period}):\n`;
    exp.highlights.forEach(h => {
      text += `  - ${h}\n`;
    });
  });
  text += `\nEducación:\n`;
  cv.education.forEach(edu => {
    text += `* ${edu.degree} en ${edu.institution} (${edu.period})\n`;
  });

  isAnalyzing.value = true;
  apiError.value = '';
  
  try {
    const jobTitle = selectedJob.value.title;
    const jobCompany = selectedJob.value.company;
    const cvName = `CV Adaptado: ${jobTitle} (${jobCompany})`;
    
    const res = await fetch(`${API_BASE}/cv/text`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: cvName, text: text })
    });
    
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || 'Error al guardar el nuevo CV de texto');
    }
    const newCv = await res.json();
    
    // Agregar a la lista de CVs y hacerlo activo
    cvs.value.unshift(newCv);
    activeCvId.value = newCv.id;
    
    // Disparar el re-análisis
    const response = await fetch(`${API_BASE}/analysis/match?job_offer_id=${selectedJobId.value}&base_cv_id=${newCv.id}`, {
      method: 'POST'
    });
    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || 'Error al recalcular el match rate');
    }
    const data = await response.json();
    activeAnalysis.value = data;
    
    // Regresar al Paso 2 para ver el resultado
    currentStep.value = 2;
    alert(`¡Currículum guardado y re-analizado con éxito! Nueva compatibilidad: ${data.match_rate}%`);
  } catch (err) {
    apiError.value = err.message || 'Error al re-analizar la compatibilidad.';
    console.error(err);
  } finally {
    isAnalyzing.value = false;
  }
}

// Subir PDF
async function handleCvUpload() {
  if (!uploadFile.value) return;
  const formData = new FormData();
  formData.append('file', uploadFile.value);
  if (customCvName.value) {
    formData.append('name', customCvName.value);
  }
  isAnalyzing.value = true;
  try {
    const res = await fetch(`${API_BASE}/cv/upload`, { method: 'POST', body: formData });
    if (!res.ok) throw new Error();
    const data = await res.json();
    cvs.value.unshift(data);
    activeCvId.value = data.id;
    showAddCvModal.value = false;
    uploadFile.value = null;
    customCvName.value = '';
  } catch (err) {
    alert("Error al procesar el archivo PDF.");
  } finally {
    isAnalyzing.value = false;
  }
}

// Subir Texto Plano
async function handleCvTextSubmit() {
  if (!customCvName.value || !customCvText.value) return;
  isAnalyzing.value = true;
  try {
    const res = await fetch(`${API_BASE}/cv/text`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: customCvName.value, text: customCvText.value })
    });
    if (!res.ok) throw new Error();
    const data = await res.json();
    cvs.value.unshift(data);
    activeCvId.value = data.id;
    showAddCvModal.value = false;
    customCvName.value = '';
    customCvText.value = '';
  } catch (err) {
    alert("Error al guardar currículum.");
  } finally {
    isAnalyzing.value = false;
  }
}

// Eliminar Oferta
async function deleteJob(jobId) {
  if (!confirm('¿Deseas descartar esta oferta de trabajo?')) return;
  try {
    const res = await fetch(`${API_BASE}/jobs/${jobId}`, { method: 'DELETE' });
    if (res.ok) {
      jobs.value = jobs.value.filter(j => j.id !== jobId);
      if (selectedJobId.value === jobId) {
        selectedJobId.value = null;
        activeAnalysis.value = null;
        activeAdaptedCv.value = null;
        currentStep.value = 1;
      }
    }
  } catch (err) {
    console.error(err);
  }
}

// Marcar como contactado y ver oferta
async function viewOffer(job) {
  try {
    // Si ya está aplicado, solo abrir el link
    if (job.status === 'APLICADO') {
      window.open(job.url, '_blank');
      return;
    }
    const res = await fetch(`${API_BASE}/jobs/${job.id}/status?status=APLICADO`, { method: 'PATCH' });
    if (res.ok) {
      const index = jobs.value.findIndex(j => j.id === job.id);
      if (index !== -1) jobs.value[index].status = 'APLICADO';
      window.open(job.url, '_blank');
    } else {
      window.open(job.url, '_blank');
    }
  } catch (e) {
    console.error(e);
    window.open(job.url, '_blank');
  }
}

// Agregar habilidad a lista en caliente
function addSkill(type) {
  const input = prompt("Introduce la nueva habilidad:");
  if (input && input.trim()) {
    if (type === 'front') editableCv.value.skillsFrontend.push(input.trim());
    if (type === 'back') editableCv.value.skillsBackend.push(input.trim());
    if (type === 'other') editableCv.value.skillsOther.push(input.trim());
  }
}

function removeSkill(type, index) {
  if (type === 'front') editableCv.value.skillsFrontend.splice(index, 1);
  if (type === 'back') editableCv.value.skillsBackend.splice(index, 1);
  if (type === 'other') editableCv.value.skillsOther.splice(index, 1);
}

// Agregar ítem de experiencia
function addExperienceItem() {
  editableCv.value.experience.push({
    company: 'Nueva Empresa',
    position: 'Nueva Posición',
    period: '2026 - Presente',
    highlights: ['Logro o responsabilidad 1']
  });
}

function removeExperienceItem(index) {
  editableCv.value.experience.splice(index, 1);
}

function addHighlight(jobIndex) {
  const text = prompt("Añade un punto de logro o responsabilidad técnica:");
  if (text && text.trim()) {
    editableCv.value.experience[jobIndex].highlights.push(text.trim());
  }
}

function removeHighlight(jobIndex, highlightIndex) {
  editableCv.value.experience[jobIndex].highlights.splice(highlightIndex, 1);
}

// Generación e impresión de PDF del CV Adaptado
function downloadPdfCv() {
  const cv = editableCv.value;
  if (!cv.name) return;
  
  // Detectar idioma basado en palabras comunes de inglés en el resumen profesional
  const isEnglish = /\b(the|and|highly|experienced|developer|engineer|with|summary|professional|work|skills|experience)\b/i.test(cv.profileSummary || '');
  
  const titles = isEnglish ? {
    title: 'Curriculum Vitae',
    summary: 'Professional Summary',
    skills: 'Technical Skills',
    frontend: 'Frontend',
    backend: 'Backend',
    databases: 'Databases & Tools',
    experience: 'Work Experience',
    education: 'Education & Certifications'
  } : {
    title: 'Currículum Vitae',
    summary: 'Perfil Profesional',
    skills: 'Habilidades Técnicas',
    frontend: 'Frontend',
    backend: 'Backend',
    databases: 'Bases de Datos & Herramientas',
    experience: 'Experiencia Laboral',
    education: 'Educación & Certificaciones'
  };

  const printWindow = window.open('', '_blank');
  printWindow.document.write(`
    <html>
    <head>
      <title>${titles.title} - ${cv.name}</title>
      <style>
        body {
          font-family: 'Helvetica Neue', Arial, sans-serif;
          color: #1e293b;
          padding: 40px;
          max-width: 800px;
          margin: 0 auto;
          line-height: 1.6;
        }
        h1 {
          font-size: 26px;
          margin-bottom: 6px;
          color: #0f172a;
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }
        .cv-header-container {
          display: flex;
          justify-content: space-between;
          align-items: center;
          border-bottom: 2px solid #8b5cf6;
          padding-bottom: 12px;
          margin-bottom: 24px;
        }
        .cv-header-text {
          flex: 1;
        }
        .cv-header-photo img {
          width: 85px;
          height: 85px;
          border-radius: 50%;
          object-fit: cover;
          border: 2px solid #8b5cf6;
          margin-left: 20px;
        }
        .contact-info {
          font-size: 13px;
          color: #475569;
          margin-bottom: 0;
          border-bottom: none;
          padding-bottom: 0;
        }
        .contact-info span {
          margin-right: 18px;
        }
        h2 {
          font-size: 16px;
          color: #0f172a;
          border-bottom: 1px solid #e2e8f0;
          padding-bottom: 6px;
          margin-top: 24px;
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }
        .summary {
          font-size: 13.5px;
          color: #334155;
          margin-bottom: 20px;
        }
        .skills-grid {
          margin-bottom: 20px;
          font-size: 13px;
        }
        .skills-row {
          margin-bottom: 6px;
        }
        .skills-row strong {
          color: #1e293b;
        }
        .job-item {
          margin-bottom: 18px;
        }
        .job-header {
          display: flex;
          justify-content: space-between;
          font-weight: bold;
          font-size: 13.5px;
          color: #0f172a;
          margin-bottom: 4px;
        }
        .job-position {
          color: #7c3aed;
        }
        ul {
          margin: 4px 0 0 18px;
          padding: 0;
        }
        li {
          font-size: 13px;
          margin-bottom: 4px;
          color: #334155;
        }
        @media print {
          body {
            padding: 20px;
          }
        }
      </style>
    </head>
    <body>
      <div class="cv-header-container">
        <div class="cv-header-text">
          <h1>${cv.name}</h1>
          <div class="contact-info">
            <span>✉️ ${cv.email}</span>
            <span>📞 ${cv.phone}</span>
            <span>📍 ${cv.location}</span>
          </div>
        </div>
        ${photoBase64.value ? `
        <div class="cv-header-photo">
          <img src="${photoBase64.value}" alt="Foto Perfil" />
        </div>` : ''}
      </div>
      
      <h2>${titles.summary}</h2>
      <div class="summary">${cv.profileSummary}</div>
      
      <h2>${titles.skills}</h2>
      <div class="skills-grid">
        <div class="skills-row" v-if="cv.skillsFrontend.length">
          <strong>${titles.frontend}:</strong> ${cv.skillsFrontend.join(', ')}
        </div>
        <div class="skills-row" v-if="cv.skillsBackend.length">
          <strong>${titles.backend}:</strong> ${cv.skillsBackend.join(', ')}
        </div>
        <div class="skills-row" v-if="cv.skillsOther.length">
          <strong>${titles.databases}:</strong> ${cv.skillsOther.join(', ')}
        </div>
      </div>
      
      <h2>${titles.experience}</h2>
      ${cv.experience.map(exp => `
        <div class="job-item">
          <div class="job-header">
            <span class="job-position">${exp.position} — <span style="font-weight: normal; color: #1e293b;">${exp.company}</span></span>
            <span>${exp.period}</span>
          </div>
          <ul>
            ${exp.highlights.map(h => `<li>${h}</li>`).join('')}
          </ul>
        </div>
      `).join('')}
      
      <h2>${titles.education}</h2>
      ${cv.education.map(edu => `
        <div class="job-item">
          <div class="job-header">
            <span>${edu.degree} — <span style="font-weight: normal; color: #1e293b;">${edu.institution}</span></span>
            <span>${edu.period}</span>
          </div>
        </div>
      `).join('')}
      
      <script>
        window.onload = function() {
          window.print();
        }
      <\/script>
    </body>
    </html>
  `);
  printWindow.document.close();
}

const selectedJob = computed(() => {
  return jobs.value.find(j => j.id === selectedJobId.value) || null;
});

const filteredJobs = computed(() => {
  return jobs.value.filter(j => j.status === activeTab.value);
});

function formatDate(dateStr) {
  if (!dateStr) return 'Reciente';
  const d = new Date(dateStr);
  return d.toLocaleDateString('es-ES', { day: '2-digit', month: 'short' });
}

onMounted(async () => {
  await fetchJobs();
  await fetchCvs();
});

onUnmounted(() => {
  if (eventSource) eventSource.close();
});
</script>

<template>
  <div class="step-app-layout">
    
    <!-- Barra Superior -->
    <header class="app-header">
      <div class="header-logo">
        <span class="icon-gemini">✦</span>
        <h1>AI Job Search Optimizer</h1>
      </div>
      
      <div class="header-actions">
        <div class="cv-selector-container">
          <label>CV Base:</label>
          <select v-model="activeCvId" @change="selectedJobId && selectJob(selectedJobId)">
            <option v-for="cv in cvs" :key="cv.id" :value="cv.id">{{ cv.name }}</option>
            <option v-if="cvs.length === 0" disabled>Sube un CV...</option>
          </select>
          <button class="btn btn-secondary btn-sm" @click="showAddCvModal = true">+ Cargar nuevo</button>
        </div>
      </div>
    </header>

    <!-- Flujo Vertical por Bloques (Pasos) -->
    <main class="vertical-steps-flow">
      
      <!-- ================= PASO 1: BÚSQUEDA Y SCRAPING ================= -->
      <section class="step-block glass" :class="{ 'step-inactive': currentStep < 1 }">
        <div class="step-badge">Paso 1</div>
        <div class="step-header-desc">
          <h2>Buscar Ofertas de Empleo Remoto (Scraping)</h2>
          <p>Realiza búsquedas masivas automatizadas en tiempo real en LinkedIn e Indeed.</p>
        </div>

        <!-- Formulario e Inputs de búsqueda -->
        <div class="search-form-row">
          <div class="form-group flex-2">
            <label>¿Qué puesto buscas?</label>
            <select v-model="searchPosition">
              <option value="Desarrollador Fullstack">Desarrollador Fullstack</option>
              <option value="Desarrollador Backend">Desarrollador Backend</option>
              <option value="Desarrollador Frontend">Desarrollador Frontend</option>
              <option value="DevOps Engineer">DevOps Engineer</option>
              <option value="Desarrollador de IA">Desarrollador de IA</option>
              <option value="Analista de Datos">Analista de Datos</option>
              <option value="Data Engineer">Data Engineer</option>
              <option value="QA Engineer">QA Engineer</option>
              <option value="Mobile Developer">Mobile Developer</option>
            </select>
          </div>
          <div class="form-group flex-2">
            <label>Tecnología</label>
            <select v-model="searchTechnology">
              <option value="">Cualquiera</option>
              <option value="Python">Python</option>
              <option value="PHP">PHP</option>
              <option value="JavaScript">JavaScript / TypeScript</option>
              <option value="Java">Java</option>
              <option value="C#">C# / .NET</option>
              <option value="Go">Go</option>
              <option value="Ruby">Ruby</option>
              <option value="C++">C++</option>
              <option value="React">React</option>
              <option value="Vue">Vue.js</option>
              <option value="Node">Node.js</option>
            </select>
          </div>
          <div class="form-group flex-2">
            <label>País</label>
            <select v-model="searchLocation">
              <option value="LATAM">Latinoamérica (General)</option>
              <option value="España">España</option>
              <option value="México">México</option>
              <option value="Colombia">Colombia</option>
              <option value="Argentina">Argentina</option>
              <option value="Chile">Chile</option>
              <option value="Perú">Perú</option>
            </select>
          </div>
          <div class="form-group flex-1">
            <label>Modalidad</label>
            <select v-model="searchModality">
              <option value="Remoto">Remoto</option>
              <option value="Híbrido">Híbrido</option>
              <option value="Presencial">Presencial</option>
              <option value="Cualquiera">Cualquiera</option>
            </select>
          </div>
          <div class="form-group flex-1">
            <label>Antigüedad</label>
            <select v-model="searchTimeRange">
              <option value="r86400">Últimas 24 horas</option>
              <option value="r259200">Últimos 3 días</option>
              <option value="r604800">Última semana</option>
              <option value="r2592000">Último mes</option>
            </select>
          </div>
        </div>
        
        <div class="search-options-row" style="display: flex; gap: 20px; margin-bottom: 20px; align-items: center; flex-wrap: wrap;">
          <div class="sources-group" style="display: flex; gap: 15px; align-items: center;">
            <span class="options-label" style="font-weight: bold; font-size: 14px;">Fuentes:</span>
            <label style="display: flex; align-items: center; gap: 5px; font-size: 14px; cursor: pointer;">
              <input type="checkbox" v-model="sources.linkedin" /> <span style="background: #0077b5; color: white; padding: 1px 4px; border-radius: 3px; font-size: 12px; font-weight: bold;">in</span> LinkedIn
            </label>
            <label style="display: flex; align-items: center; gap: 5px; font-size: 14px; cursor: pointer;">
              <input type="checkbox" v-model="sources.indeed" /> <span style="background: #003A9B; color: white; padding: 1px 4px; border-radius: 3px; font-size: 12px; font-weight: bold;">💼</span> Indeed
            </label>
            <label style="display: flex; align-items: center; gap: 5px; font-size: 14px; cursor: pointer;">
              <input type="checkbox" v-model="sources.remoteok" /> <span style="background: #ff4742; color: white; padding: 1px 4px; border-radius: 3px; font-size: 12px; font-weight: bold;">🌐</span> RemoteOK
            </label>
          </div>
          <div class="form-group form-btn-align" style="margin-left: auto;">
            <button class="btn btn-secondary" @click="clearConsole" style="margin-right: 10px;">Limpiar Búsquedas</button>
            <button class="btn btn-primary" :disabled="isScraping" @click="startScrape" style="min-width: 150px;">
              <span v-if="isScraping" class="spinner"></span>
              {{ isScraping ? 'Buscando...' : 'Buscar Empleos' }}
            </button>
          </div>
        </div>

        <!-- Consola de Progreso en Tiempo Real (Estilo web-scraping-clientes) -->
        <div class="console-log-container" v-if="isScraping || logs.length > 1">
          <div class="console-header">
            <span>Consola de Extracción en Tiempo Real</span>
            <div style="display: flex; gap: 15px; align-items: center;">
              <span class="found-badge">Encontrados: {{ foundCount }}</span>
            </div>
          </div>
          <div class="console-body" ref="consoleLogsContainer">
            <div 
              v-for="(log, idx) in logs" 
              :key="idx" 
              class="log-line" 
              :class="log.type"
            >
              {{ log.message }}
            </div>
          </div>
        </div>

        <p v-if="apiError" class="error-msg">{{ apiError }}</p>

        <!-- Resultados en Tarjetas (Cards Grid) -->
        <div class="results-title-row" v-if="jobs.length > 0" style="display: flex; justify-content: space-between; align-items: center;">
          <h3>Ofertas de Empleo ({{ filteredJobs.length }})</h3>
          <div class="tabs-row" style="display: flex; gap: 10px;">
            <button 
              class="btn btn-sm" 
              :class="activeTab === 'PENDIENTE' ? 'btn-primary' : 'btn-secondary'" 
              @click="activeTab = 'PENDIENTE'">
              Nuevas / Pendientes
            </button>
            <button 
              class="btn btn-sm" 
              :class="activeTab === 'APLICADO' ? 'btn-primary' : 'btn-secondary'" 
              @click="activeTab = 'APLICADO'">
              Contactados
            </button>
          </div>
        </div>

        <div class="cards-grid">
          <div 
            v-for="job in filteredJobs" 
            :key="job.id" 
            class="job-glass-card" 
            :class="{ selected: selectedJobId === job.id }"
            @click="selectJob(job.id)"
          >
            <div class="card-top">
              <span class="job-source" :class="job.source.toLowerCase()">{{ job.source }}</span>
              <span class="job-card-date">{{ formatDate(job.published_at) }}</span>
            </div>
            <h4 class="job-card-title">{{ job.title }}</h4>
            <div class="job-card-mid">
              <span class="company-name">🏢 {{ job.company }}</span>
              <span class="job-card-loc">📍 {{ job.location }}</span>
            </div>
            <div class="card-actions-row">
              <button class="btn btn-secondary btn-sm" @click.stop="deleteJob(job.id)">Descartar</button>
              <button class="btn btn-accent btn-sm" @click.stop="viewOffer(job)">Ver Oferta ↗</button>
            </div>
          </div>
        </div>
        
        <div v-if="jobs.length > 0 && filteredJobs.length === 0" style="text-align: center; margin-top: 20px; color: #94a3b8;">
          No hay ofertas en esta categoría.
        </div>
      </section>

      <!-- ================= PASO 2: COMPATIBILIDAD (MATCH RATE) ================= -->
      <section class="step-block glass" :class="{ 'step-inactive': currentStep < 2 }">
        <div class="step-badge">Paso 2</div>
        <div class="step-header-desc">
          <h2>Evaluar Ajuste de tu CV con el Puesto</h2>
          <p>Revisa la descripción técnica de la oferta seleccionada y calcula tu tasa de compatibilidad con Gemini AI.</p>
        </div>

        <div v-if="selectedJob" class="step-subcontent">
          <!-- Detalles del Job Seleccionado -->
          <div class="selected-job-banner">
            <h3>{{ selectedJob.title }} en <span class="highlight">{{ selectedJob.company }}</span></h3>
            <span class="banner-location">📍 {{ selectedJob.location }}</span>
          </div>

          <!-- Lado a Lado: Descripción del Puesto y Análisis de Match -->
          <div class="match-grid">
            
            <!-- Izquierda: Descripción -->
            <div class="sub-pane glass-inner">
              <h5>Descripción de la Oferta</h5>
              <div class="desc-content-box">{{ selectedJob.description }}</div>
            </div>

            <!-- Derecha: Análisis IA -->
            <div class="sub-pane glass-inner">
              <h5>Análisis de Compatibilidad (Match Rate)</h5>
              
              <div v-if="!activeAnalysis" class="run-match-ai-box">
                <p>Usa Gemini 2.5 Flash para comparar la oferta con tu CV base y obtener un diagnóstico técnico de inmediato con porcentaje.</p>
                <button class="btn btn-accent btn-lg mt-4" :disabled="isAnalyzing" @click="runMatchAnalysis">
                  <span v-if="isAnalyzing" class="spinner"></span>
                  {{ isAnalyzing ? 'Analizando...' : 'Calcular Compatibilidad' }}
                </button>
                <p v-if="apiError" class="error-msg mt-3">{{ apiError }}</p>
              </div>

              <div v-else class="match-diagnostics-details">
                <!-- Porcentaje Circular (Corregido a match_rate) -->
                <div class="circular-score-card">
                  <div class="progress-ring-container">
                    <svg class="progress-ring" width="100" height="100">
                      <circle class="progress-ring-circle-bg" stroke="#1e293b" stroke-width="6" fill="transparent" r="42" cx="50" cy="50" />
                      <circle 
                        class="progress-ring-circle" 
                        :stroke="activeAnalysis.match_rate > 75 ? '#10b981' : activeAnalysis.match_rate > 50 ? '#f59e0b' : '#ef4444'" 
                        stroke-width="6" 
                        fill="transparent" 
                        r="42" 
                        cx="50" 
                        cy="50" 
                        :stroke-dasharray="2 * Math.PI * 42"
                        :stroke-dashoffset="2 * Math.PI * 42 * (1 - activeAnalysis.match_rate / 100)"
                      />
                    </svg>
                    <div class="score-text-inner">{{ activeAnalysis.match_rate }}%</div>
                  </div>
                  <span>Porcentaje de Ajuste (ATS)</span>
                </div>

                <!-- Fortalezas -->
                <div class="diagnostic-section">
                  <h6>Fortalezas en tu perfil:</h6>
                  <ul>
                    <li v-for="s in activeAnalysis.strengths" :key="s">{{ s }}</li>
                  </ul>
                </div>

                <!-- Palabras Clave Faltantes -->
                <div class="diagnostic-section">
                  <h6>Palabras Clave / Habilidades Faltantes:</h6>
                  <div class="tags-row">
                    <span v-for="kw in activeAnalysis.missing_keywords" :key="kw" class="missing-tag">{{ kw }}</span>
                  </div>
                </div>

                <!-- Debilidades -->
                <div v-if="activeAnalysis.weaknesses?.length" class="diagnostic-section">
                  <h6>Brechas a cubrir:</h6>
                  <ul>
                    <li v-for="w in activeAnalysis.weaknesses" :key="w">{{ w }}</li>
                  </ul>
                </div>

                <!-- Recomendaciones -->
                <div class="diagnostic-section">
                  <h6>Recomendaciones de Adaptación:</h6>
                  <div class="text-raw-recommendations">{{ activeAnalysis.analysis_details }}</div>
                </div>

                <!-- Botón de siguiente paso -->
                <button class="btn btn-accent w-full mt-4" :disabled="isAdapting" @click="runCvAdaptation">
                  <span v-if="isAdapting" class="spinner"></span>
                  Proceder a Optimizar CV
                </button>
                <p v-if="apiError" class="error-msg mt-3">{{ apiError }}</p>
              </div>
            </div>

          </div>
        </div>

        <div v-else class="step-placeholder-msg">
          <p>Selecciona una oferta de empleo del listado de arriba (Paso 1) para activar este paso.</p>
        </div>
      </section>

      <!-- ================= PASO 3: CREADOR Y EXPORTACIÓN DE CV (PDF) ================= -->
      <section class="step-block glass" :class="{ 'step-inactive': currentStep < 3 }">
        <div class="step-badge">Paso 3</div>
        <div class="step-header-desc">
          <h2>Creador y Editor de CV Inteligente (Exportar PDF)</h2>
          <p>Gemini ha adaptado tu información para coincidir con la vacante. Puedes modificar los datos directamente y descargar el currículum formateado profesionalmente en PDF.</p>
        </div>

        <div v-if="selectedJob && activeAdaptedCv" class="step-subcontent">
          <div class="cv-editor-layout">
            
            <!-- Encabezado de acciones del CV -->
            <div class="editor-action-bar">
              <span class="editor-info">📝 Edita los campos autocompletados según la oferta</span>
              <div class="editor-actions-buttons">
                <button class="btn btn-primary" @click="saveAndReanalyzeCv" :disabled="isAnalyzing">
                  <span v-if="isAnalyzing" class="spinner"></span>
                  🔄 Guardar y Re-Analizar Match
                </button>
                <button class="btn btn-accent" @click="downloadPdfCv">
                  🖨️ Descargar CV en PDF
                </button>
              </div>
            </div>

            <!-- Formulario del Creador de CV -->
            <div class="cv-creator-form glass-inner mt-4">
              
              <div class="personal-info-header-row">
                <!-- Selector de Foto -->
                <div class="photo-uploader-box">
                  <div class="avatar-preview">
                    <img v-if="photoBase64" :src="photoBase64" alt="Foto Perfil" />
                    <div v-else class="avatar-placeholder">
                      <span>📷</span>
                    </div>
                  </div>
                  <div class="avatar-buttons">
                    <input type="file" ref="photoInput" accept="image/*" @change="onPhotoSelected" style="display: none" />
                    <button class="btn btn-secondary btn-xs" @click="$refs.photoInput.click()">Subir Foto</button>
                    <button v-if="photoBase64" class="btn btn-remove-avatar" @click="photoBase64 = ''">&times;</button>
                  </div>
                </div>

                <!-- Fila Datos Personales -->
                <div class="form-row-grid flex-1">
                  <div class="form-group">
                    <label>Nombre Completo</label>
                    <input type="text" v-model="editableCv.name" />
                  </div>
                  <div class="form-group">
                    <label>Correo Electrónico</label>
                    <input type="text" v-model="editableCv.email" />
                  </div>
                  <div class="form-group">
                    <label>Teléfono</label>
                    <input type="text" v-model="editableCv.phone" />
                  </div>
                  <div class="form-group">
                    <label>Ubicación</label>
                    <input type="text" v-model="editableCv.location" />
                  </div>
                </div>
              </div>

              <!-- Resumen Profesional -->
              <div class="form-group mt-4">
                <label>Perfil Profesional Adaptado</label>
                <textarea v-model="editableCv.profileSummary" rows="4"></textarea>
              </div>

              <!-- Habilidades Técnicas -->
              <div class="skills-editor-section mt-4">
                <div class="skills-box-edit">
                  <div class="skills-edit-header">
                    <label>Habilidades Frontend</label>
                    <button class="btn btn-secondary btn-sm" @click="addSkill('front')">+ Añadir</button>
                  </div>
                  <div class="editable-tags-row">
                    <span v-for="(skill, idx) in editableCv.skillsFrontend" :key="idx" class="tag-edit">
                      {{ skill }} <span class="tag-delete-x" @click="removeSkill('front', idx)">&times;</span>
                    </span>
                  </div>
                </div>

                <div class="skills-box-edit">
                  <div class="skills-edit-header">
                    <label>Habilidades Backend</label>
                    <button class="btn btn-secondary btn-sm" @click="addSkill('back')">+ Añadir</button>
                  </div>
                  <div class="editable-tags-row">
                    <span v-for="(skill, idx) in editableCv.skillsBackend" :key="idx" class="tag-edit bg-violet-tag">
                      {{ skill }} <span class="tag-delete-x" @click="removeSkill('back', idx)">&times;</span>
                    </span>
                  </div>
                </div>

                <div class="skills-box-edit">
                  <div class="skills-edit-header">
                    <label>Bases de Datos & Cloud</label>
                    <button class="btn btn-secondary btn-sm" @click="addSkill('other')">+ Añadir</button>
                  </div>
                  <div class="editable-tags-row">
                    <span v-for="(skill, idx) in editableCv.skillsOther" :key="idx" class="tag-edit bg-emerald-tag">
                      {{ skill }} <span class="tag-delete-x" @click="removeSkill('other', idx)">&times;</span>
                    </span>
                  </div>
                </div>
              </div>

              <!-- Experiencia Laboral -->
              <div class="experience-editor-section mt-4">
                <div class="exp-title-row">
                  <label>Experiencia Laboral Adaptada</label>
                  <button class="btn btn-secondary btn-sm" @click="addExperienceItem">+ Agregar Puesto</button>
                </div>

                <div v-for="(exp, expIdx) in editableCv.experience" :key="expIdx" class="exp-job-card mt-3">
                  <div class="job-card-edit-header">
                    <h5>Trabajo #{{ expIdx + 1 }}</h5>
                    <button class="btn-delete-job" @click="removeExperienceItem(expIdx)">&times; Eliminar</button>
                  </div>
                  <div class="form-row-grid mt-2">
                    <div class="form-group">
                      <label>Nombre de la Empresa</label>
                      <input type="text" v-model="exp.company" />
                    </div>
                    <div class="form-group">
                      <label>Cargo / Posición</label>
                      <input type="text" v-model="exp.position" />
                    </div>
                    <div class="form-group">
                      <label>Período (Fechas)</label>
                      <input type="text" v-model="exp.period" />
                    </div>
                  </div>

                  <div class="form-group mt-3">
                    <div class="highlights-edit-header">
                      <label>Logros y Responsabilidades Clave (Alineadas con palabras clave ATS)</label>
                      <button class="btn btn-secondary btn-sm" @click="addHighlight(expIdx)">+ Añadir Logro</button>
                    </div>
                    <ul class="editable-highlights-list">
                      <li v-for="(hl, hlIdx) in exp.highlights" :key="hlIdx">
                        <input type="text" v-model="exp.highlights[hlIdx]" class="highlight-input-edit" />
                        <span class="btn-delete-hl" @click="removeHighlight(expIdx, hlIdx)">&times;</span>
                      </li>
                    </ul>
                  </div>
                </div>
              </div>

              <!-- Educación -->
              <div class="education-editor-section mt-4">
                <label>Educación & Certificaciones</label>
                <div v-for="(edu, eduIdx) in editableCv.education" :key="eduIdx" class="form-row-grid mt-2">
                  <div class="form-group">
                    <label>Institución</label>
                    <input type="text" v-model="edu.institution" />
                  </div>
                  <div class="form-group">
                    <label>Grado / Certificación</label>
                    <input type="text" v-model="edu.degree" />
                  </div>
                  <div class="form-group">
                    <label>Período</label>
                    <input type="text" v-model="edu.period" />
                  </div>
                </div>
              </div>

            </div>

          </div>
        </div>

        <div class="step-placeholder-msg" v-else>
          <p>Genera el CV optimizado en el Paso 2 para habilitar este bloque y comenzar a editar.</p>
        </div>
      </section>

    </main>

    <!-- Modal para Agregar CV -->
    <div v-if="showAddCvModal" class="modal-backdrop">
      <div class="modal-content glass">
        <div class="modal-header">
          <h3>Cargar Currículum Base</h3>
          <button class="btn-close" @click="showAddCvModal = false">×</button>
        </div>

        <div class="modal-tabs">
          <button :class="{ active: cvModalTab === 'upload' }" @click="cvModalTab === 'upload'">Subir PDF</button>
          <button :class="{ active: cvModalTab === 'text' }" @click="cvModalTab = 'text'">Texto Plano</button>
        </div>

        <div class="modal-body">
          <div v-if="cvModalTab === 'upload'">
            <div class="form-group">
              <label>Nombre Identificador</label>
              <input type="text" v-model="customCvName" placeholder="Ej: CV Eliecer Backend" />
            </div>
            <div class="upload-dropzone">
              <input type="file" accept=".pdf" @change="onFileChange" id="pdf-input-file" />
              <label for="pdf-input-file">
                <div class="dropzone-text">
                  <span>📄</span>
                  <p v-if="!uploadFile">Selecciona un archivo PDF</p>
                  <p v-else class="selected-file">{{ uploadFile.name }}</p>
                </div>
              </label>
            </div>
            <button class="btn btn-primary w-full mt-4" :disabled="!uploadFile" @click="handleCvUpload">
              Extraer y Guardar
            </button>
          </div>

          <div v-if="cvModalTab === 'text'">
            <div class="form-group">
              <label>Nombre del CV</label>
              <input type="text" v-model="customCvName" placeholder="Ej: CV Copiado Portafolio" />
            </div>
            <div class="form-group">
              <label>Texto Completo del Currículum</label>
              <textarea v-model="customCvText" rows="8" placeholder="Pega el contenido aquí..."></textarea>
            </div>
            <button class="btn btn-primary w-full mt-4" :disabled="!customCvName || !customCvText" @click="handleCvTextSubmit">
              Guardar CV de Texto
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
