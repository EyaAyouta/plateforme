"""
CV Extraction Microservice — Flask API
Adapté depuis le notebook cv_extraction_pipelineF
Endpoint: POST /extract  (multipart/form-data, champ "cv")
Retourne: JSON structuré compatible avec le modèle Candidat du projet
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from pathlib import Path
import tempfile, os, re, json

app = Flask(__name__)
CORS(app)

# ─────────────────────────────────────────────────────────────────────────────
# SKILL ONTOLOGY — 300+ mots-clés techniques
# ─────────────────────────────────────────────────────────────────────────────
SKILL_ONTOLOGY = {
    "languages": [
        "python","javascript","typescript","java","c","c++","c#","go","rust","swift",
        "kotlin","php","ruby","scala","r","matlab","bash","powershell","sql","html","css",
        "dart","elixir","haskell","lua","perl","groovy","solidity","assembly","cobol",
    ],
    "frameworks": [
        "react","angular","vue","svelte","next.js","nuxt","django","flask","fastapi",
        "spring","express","rails","laravel","nestjs","graphql","rest","grpc","bootstrap",
        "tailwind","material-ui","redux","mobx","rxjs","prisma","mongoose","sequelize",
    ],
    "data_ml": [
        "machine learning","deep learning","nlp","computer vision","tensorflow","pytorch",
        "keras","scikit-learn","pandas","numpy","matplotlib","seaborn","opencv","hugging face",
        "transformers","bert","gpt","llm","rag","langchain","spark","hadoop","airflow",
        "dbt","mlflow","weights & biases","xgboost","lightgbm","catboost",
    ],
    "cloud_devops": [
        "aws","azure","gcp","docker","kubernetes","terraform","ansible","jenkins",
        "github actions","gitlab ci","circleci","linux","nginx","apache","prometheus",
        "grafana","elk","kafka","rabbitmq","redis","memcached","cdn","serverless","lambda",
    ],
    "databases": [
        "mongodb","postgresql","mysql","sqlite","oracle","sql server","firebase",
        "dynamodb","cassandra","neo4j","elasticsearch","influxdb","snowflake","bigquery",
    ],
    "tools": [
        "git","jira","confluence","figma","sketch","postman","insomnia","vscode",
        "intellij","eclipse","jupyter","tableau","power bi","excel","notion","slack","trello",
    ],
    "soft_skills": [
        "leadership","communication","teamwork","problem solving","creativity","adaptability",
        "time management","critical thinking","collaboration","agile","scrum","kanban",
    ],
}

# ─────────────────────────────────────────────────────────────────────────────
# SECTION PATTERNS
# ─────────────────────────────────────────────────────────────────────────────
SECTION_PATTERNS = {
    'summary':        r'^(summary|profile|about\s*me|professional\s+summary|objective|career\s+objective|à\s*propos|profil)',
    'experience':     r'^(experience|work\s+experience|employment|career|work\s+history|professional\s+experience|expérience|parcours\s+professionnel)',
    'education':      r'^(education|academic|qualifications?|degrees?|studies|schooling|university|formation|études|diplômes?)',
    'skills':         r'^(skills?|technical\s+skills?|core\s+competencies|competencies|expertise|technologies|compétences|tech\s+stack)',
    'certifications': r'^(certif|licenses?|accreditation|credentials?|courses?|training|formations?\s+complémentaires)',
    'languages':      r'^(languages?|spoken\s+languages?|linguistic|langues?)',
    'projects':       r'^(projects?|portfolio|open.?source|personal\s+projects?|projets?)',
    'awards':         r'^(awards?|honors?|achievements?|recognition|scholarships?|récompenses?|distinctions?)',
    'publications':   r'^(publications?|papers?|research|conferences?)',
    'volunteer':      r'^(volunteer|community|social|extracurricular|bénévolat)',
    'references':     r'^(references?|referees?|références?)',
}

# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 — TEXT EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────
def extract_text(filepath: str) -> str:
    ext = Path(filepath).suffix.lower()
    text = ''

    if ext == '.pdf':
        try:
            import pdfplumber
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text += t + '\n\n'
        except Exception:
            pass

        if not text.strip():
            try:
                from pypdf import PdfReader
                reader = PdfReader(filepath)
                for page in reader.pages:
                    text += (page.extract_text() or '') + '\n\n'
            except Exception:
                pass

    elif ext == '.docx':
        try:
            import docx2txt
            text = docx2txt.process(filepath)
        except Exception:
            pass

    elif ext in ('.txt', '.md'):
        with open(filepath, encoding='utf-8', errors='ignore') as f:
            text = f.read()

    return text.strip()


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 — SECTION SEGMENTATION
# ─────────────────────────────────────────────────────────────────────────────
def segment_sections(text: str) -> dict:
    sections = {name: [] for name in SECTION_PATTERNS}
    sections['header'] = []
    current = 'header'

    for line in text.split('\n'):
        stripped = line.strip()
        if not stripped:
            sections[current].append('')
            continue

        matched = False
        if len(stripped) < 60:
            for section, pattern in SECTION_PATTERNS.items():
                if re.match(pattern, stripped, re.IGNORECASE):
                    current = section
                    matched = True
                    break

        if not matched:
            sections[current].append(line)

    return {k: '\n'.join(v).strip() for k, v in sections.items()}


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3 — CONTACT INFO
# ─────────────────────────────────────────────────────────────────────────────
def extract_emails(text):
    return list(set(re.findall(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', text)))

def extract_phones(text):
    pattern = r'(?:\+?[\d]{1,3}[\s.\-]?)?(?:\(?[\d]{2,4}\)?[\s.\-]?){2,4}[\d]{2,4}'
    phones = re.findall(pattern, text)
    return list(set(p.strip() for p in phones if len(re.sub(r'\D', '', p)) >= 7))

def extract_linkedin(text):
    m = re.search(r'(?:https?://)?(?:www\.)?linkedin\.com/in/([\w\-]+)', text, re.IGNORECASE)
    return f'https://linkedin.com/in/{m.group(1)}' if m else None

def extract_github(text):
    m = re.search(r'(?:https?://)?(?:www\.)?github\.com/([\w\-]+)', text, re.IGNORECASE)
    return f'https://github.com/{m.group(1)}' if m else None

def extract_website(text):
    urls = re.findall(r'https?://[^\s<>"{}|\\^`]+', text)
    return next((u for u in urls if 'linkedin' not in u and 'github' not in u), None)

def extract_location(text):
    m = re.search(r'([A-ZÀÂÉÈÊËÎÏÔÛÙÜ][a-zA-ZÀ-ÿ\s]+)[,\-–|]+\s*([A-ZÀÂÉÈÊËÎÏÔÛÙÜ][a-zA-ZÀ-ÿ\s]{2,30})', text)
    return m.group(0).strip() if m else None

def extract_name(text):
    # Strategy 1: first 2–4 word capitalized line
    for line in [l.strip() for l in text.split('\n') if l.strip()][:8]:
        words = line.split()
        if 2 <= len(words) <= 5:
            if all(w[0].isupper() for w in words if w.isalpha() and len(w) > 1):
                if not re.match(r'curriculum|resume|cv|contact|profile|profil', line, re.IGNORECASE):
                    return line

    # Strategy 2: line before first email
    emails = extract_emails(text)
    if emails:
        before = text[:text.find(emails[0])].strip().split('\n')
        before = [l.strip() for l in before if l.strip()]
        if before:
            return before[-1]
    return None


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4 — SKILLS EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────
def extract_skills(text: str) -> dict:
    found = {cat: [] for cat in SKILL_ONTOLOGY}
    text_lower = text.lower()
    for cat, keywords in SKILL_ONTOLOGY.items():
        for kw in keywords:
            pattern = r'\b' + re.escape(kw) + r'\b'
            if re.search(pattern, text_lower):
                found[cat].append(kw)
    return {k: v for k, v in found.items() if v}


# ─────────────────────────────────────────────────────────────────────────────
# STEP 5 — EXPERIENCE EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────
DATE_PATTERN = re.compile(
    r'(?:'
    r'(?:jan(?:vier)?|feb?|fév(?:rier)?|mar(?:s)?|apr?|avr(?:il)?|may|mai|jun(?:e)?|juin|'
    r'jul(?:y|let)?|aug?|août?|sep(?:t)?|oct(?:obre)?|nov(?:embre)?|dec?|déc(?:embre)?)'
    r'[\s.\-,]*\d{4}'
    r'|\d{1,2}[/\-\.]\d{4}'
    r'|Q[1-4]\s*\d{4}'
    r'|\d{4}'
    r')',
    re.IGNORECASE
)
RANGE_PATTERN = re.compile(
    r'(' + DATE_PATTERN.pattern + r')'
    r'\s*[\-–—à/]\s*'
    r'(' + DATE_PATTERN.pattern + r'|present|now|aujourd\'hui|actuel)',
    re.IGNORECASE
)

TITLE_KEYWORDS = [
    'engineer', 'developer', 'ingénieur', 'développeur', 'architect', 'architecte',
    'analyst', 'analyste', 'manager', 'lead', 'director', 'directeur', 'consultant',
    'intern', 'stagiaire', 'scientist', 'researcher', 'chercheur', 'designer',
    'devops', 'fullstack', 'frontend', 'backend', 'data', 'product', 'head',
    'officer', 'specialist', 'spécialiste', 'expert', 'technician', 'technicien',
]
COMPANY_INDICATORS = ['@', 'at', 'chez', '|', '·', '–', '-', 'at ', 'pour ', 'for ']

def extract_experience(text: str) -> list:
    entries = []
    lines = [l.strip() for l in text.split('\n') if l.strip()]

    i = 0
    while i < len(lines):
        line = lines[i]
        line_lower = line.lower()

        # Find a title line
        is_title = any(kw in line_lower for kw in TITLE_KEYWORDS)
        date_in_line = RANGE_PATTERN.search(line) or DATE_PATTERN.search(line)

        if is_title or (date_in_line and len(line) < 120):
            entry = {'title': '', 'company': '', 'start_date': '', 'end_date': '', 'description': ''}

            # Extract dates
            range_m = RANGE_PATTERN.search(line)
            if range_m:
                entry['start_date'] = range_m.group(1).strip()
                entry['end_date'] = range_m.group(2).strip()
                date_line = line[:range_m.start()].strip() + ' ' + line[range_m.end():].strip()
            else:
                date_line = line
                date_m = DATE_PATTERN.search(line)
                if date_m:
                    entry['start_date'] = date_m.group(0).strip()
                    date_line = line[:date_m.start()].strip() + ' ' + line[date_m.end():].strip()

            # Extract title + company from remaining
            date_line = date_line.strip(' |·–-')
            for sep in ['@', ' at ', ' chez ', ' | ', ' · ', ' – ', ' - ']:
                if sep in date_line:
                    parts = date_line.split(sep, 1)
                    entry['title'] = parts[0].strip()
                    entry['company'] = parts[1].strip()
                    break
            else:
                if date_line:
                    entry['title'] = date_line

            # Gather description lines
            desc_lines = []
            j = i + 1
            while j < len(lines) and j < i + 8:
                next_line = lines[j]
                if any(kw in next_line.lower() for kw in TITLE_KEYWORDS) and DATE_PATTERN.search(next_line):
                    break
                if len(next_line) > 10:
                    desc_lines.append(next_line)
                j += 1

            entry['description'] = ' '.join(desc_lines)[:400]

            if entry['title'] or entry['start_date']:
                entries.append(entry)
            i = j
        else:
            i += 1

    return entries


# ─────────────────────────────────────────────────────────────────────────────
# STEP 6 — EDUCATION EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────
DEGREE_KEYWORDS = [
    'bachelor', 'master', 'phd', 'doctorate', 'bsc', 'msc', 'mba', 'licence',
    'ingénieur', 'bts', 'dut', 'deug', 'dea', 'dess', 'doctorat', 'diplôme',
    'engineering', 'computer science', 'informatique', 'génie', 'technology',
    "b.tech", "m.tech", 'associate', 'certificate', 'certification',
    'preparatory', 'préparatoire', 'classes prépa',
]
FIELD_KEYWORDS = [
    'computer', 'software', 'data', 'information', 'electrical', 'mechanical',
    'civil', 'chemical', 'mathematics', 'physics', 'economics', 'business',
    'management', 'finance', 'marketing', 'informatique', 'mathématiques',
    'génie logiciel', 'réseaux', 'télécommunications',
]

def extract_education(text: str) -> list:
    entries = []
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    i = 0
    while i < len(lines):
        line = lines[i]
        line_lower = line.lower()
        is_degree = any(kw in line_lower for kw in DEGREE_KEYWORDS)
        if is_degree:
            entry = {'degree': '', 'field': '', 'institution': '', 'start_date': '', 'end_date': '', 'gpa': None}

            # Extract dates
            range_m = RANGE_PATTERN.search(line)
            if range_m:
                entry['start_date'] = range_m.group(1).strip()
                entry['end_date'] = range_m.group(2).strip()
                clean = line[:range_m.start()].strip() + ' ' + line[range_m.end():].strip()
            else:
                date_m = DATE_PATTERN.search(line)
                if date_m:
                    entry['end_date'] = date_m.group(0).strip()
                    clean = line[:date_m.start()].strip() + ' ' + line[date_m.end():].strip()
                else:
                    clean = line

            entry['degree'] = clean.strip(' |·–-')

            # Institution: next line or same line after separator
            for sep in [' - ', ' | ', ' @ ', ' at ', ' – ', ' chez ']:
                if sep in entry['degree']:
                    parts = entry['degree'].split(sep, 1)
                    entry['degree'] = parts[0].strip()
                    entry['institution'] = parts[1].strip()
                    break

            if not entry['institution'] and i + 1 < len(lines):
                next_l = lines[i + 1]
                if not any(kw in next_l.lower() for kw in DEGREE_KEYWORDS):
                    entry['institution'] = next_l.strip()

            # Field of study
            for kw in FIELD_KEYWORDS:
                if kw in line_lower:
                    entry['field'] = kw
                    break

            # GPA
            gpa_m = re.search(r'(?:gpa|average|moyenne)[:\s]*(\d+(?:[.,]\d+)?)', line, re.IGNORECASE)
            if gpa_m:
                entry['gpa'] = gpa_m.group(1).replace(',', '.')

            entries.append(entry)
        i += 1
    return entries


# ─────────────────────────────────────────────────────────────────────────────
# STEP 7 — LANGUAGES
# ─────────────────────────────────────────────────────────────────────────────
KNOWN_LANGUAGES = [
    'arabic', 'arabe', 'english', 'anglais', 'french', 'français', 'german', 'allemand',
    'spanish', 'espagnol', 'italian', 'italien', 'portuguese', 'portugais', 'chinese',
    'chinois', 'japanese', 'japonais', 'russian', 'russe', 'dutch', 'néerlandais',
]
PROFICIENCY_LEVELS = ['native', 'maternelle', 'fluent', 'courant', 'advanced', 'avancé',
                      'intermediate', 'intermédiaire', 'basic', 'notions', 'beginner',
                      'débutant', 'professional', 'professionnel', 'b1', 'b2', 'c1', 'c2', 'a1', 'a2']

def extract_languages(text: str) -> list:
    results = []
    text_lower = text.lower()
    for lang in KNOWN_LANGUAGES:
        if re.search(r'\b' + re.escape(lang) + r'\b', text_lower):
            # Find level near language mention
            idx = text_lower.find(lang)
            context = text_lower[max(0, idx-30):idx+60]
            level = ''
            for lvl in PROFICIENCY_LEVELS:
                if lvl in context:
                    level = lvl
                    break
            results.append({'language': lang.capitalize(), 'level': level.capitalize()})
    return results


# ─────────────────────────────────────────────────────────────────────────────
# STEP 8 — SENIORITY CALCULATION
# ─────────────────────────────────────────────────────────────────────────────
def calculate_seniority(experience_list: list, text: str):
    current_year = 2025
    # Try to get year range from experience
    years = []
    for job in experience_list:
        for date_str in [job.get('start_date', ''), job.get('end_date', '')]:
            y = re.search(r'\d{4}', str(date_str))
            if y:
                yr = int(y.group(0))
                if 1990 <= yr <= current_year:
                    years.append(yr)

    if years:
        years_exp = current_year - min(years)
    else:
        # Try to detect from text
        all_years = [int(y) for y in re.findall(r'\b(19[89]\d|20[01]\d|202[0-5])\b', text)]
        years_exp = (current_year - min(all_years)) if all_years else 0

    # Seniority level
    title_text = ' '.join([j.get('title', '') for j in experience_list]).lower() + ' ' + text.lower()
    if re.search(r'\b(executive|cto|ceo|coo|vp|vice.president|director|directeur)\b', title_text):
        seniority = 'Executive'
    elif re.search(r'\b(lead|principal|head\s+of|responsable|chef|senior|sr\.?)\b', title_text) or years_exp >= 8:
        seniority = 'Senior' if years_exp < 12 else 'Lead'
    elif years_exp >= 3:
        seniority = 'Mid'
    else:
        seniority = 'Junior'

    return years_exp, seniority


# ─────────────────────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ─────────────────────────────────────────────────────────────────────────────
def run_pipeline(filepath: str) -> dict:
    raw_text = extract_text(filepath)
    if not raw_text:
        return {'error': 'Could not extract text from file'}

    sections = segment_sections(raw_text)
    header_text = sections.get('header', '') + '\n' + raw_text[:800]

    # Contact
    emails = extract_emails(raw_text)
    phones = extract_phones(raw_text)
    contact = {
        'email':    emails[0] if emails else None,
        'phone':    phones[0] if phones else None,
        'linkedin': extract_linkedin(raw_text),
        'github':   extract_github(raw_text),
        'website':  extract_website(raw_text),
        'location': extract_location(header_text),
    }

    # Name
    name = extract_name(raw_text)

    # Skills
    skills_text = sections.get('skills', '') + '\n' + raw_text
    skills = extract_skills(skills_text)

    # Experience
    exp_text = sections.get('experience', '') or raw_text
    experience = extract_experience(exp_text)
    if not experience:
        experience = extract_experience(raw_text)

    # Education
    edu_text = sections.get('education', '') or raw_text
    education = extract_education(edu_text)
    if not education:
        education = extract_education(raw_text)

    # Languages
    lang_text = sections.get('languages', '') + '\n' + raw_text
    spoken_languages = extract_languages(lang_text)

    # Summary
    summary = sections.get('summary', '')[:600] or None

    # Seniority
    years_exp, seniority = calculate_seniority(experience, raw_text)

    # Build result — structure compatible avec le modèle Candidat
    result = {
        'name':                name,
        'contact':             contact,
        'summary':             summary,
        'skills':              skills,
        'experience':          experience,
        'education':           education,
        'spoken_languages':    spoken_languages,
        'years_of_experience': years_exp,
        'seniority_level':     seniority,
        'raw_text_length':     len(raw_text),
    }
    return result


# ─────────────────────────────────────────────────────────────────────────────
# FLASK ROUTES
# ─────────────────────────────────────────────────────────────────────────────
@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'service': 'cv-extractor'})


@app.route('/extract', methods=['POST'])
def extract():
    print('---- [PYTHON CV] Requete /extract recue ----')

    if 'cv' not in request.files:
        print('[PYTHON CV] ERROR: Pas de champ "cv" dans la requete')
        print(f'[PYTHON CV]    Champs recus: {list(request.files.keys())}')
        return jsonify({'error': 'No file provided. Use form-data field "cv"'}), 400

    file = request.files['cv']
    if not file.filename:
        print('[PYTHON CV] ERROR: Nom de fichier vide')
        return jsonify({'error': 'Empty filename'}), 400

    print(f'[PYTHON CV] OK: Fichier recu: {file.filename}')

    ext = Path(file.filename).suffix.lower()
    if ext not in ('.pdf', '.docx', '.txt', '.md'):
        print(f'[PYTHON CV] ERROR: Format non supporte: {ext}')
        return jsonify({'error': f'Unsupported format: {ext}. Use PDF, DOCX, or TXT'}), 400

    # Save to temp file
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        file.save(tmp.name)
        tmp_path = tmp.name

    print(f'[PYTHON CV] DIR: Fichier sauvegarde: {tmp_path}')
    file_size = os.path.getsize(tmp_path)
    print(f'[PYTHON CV]    Taille: {file_size / 1024:.1f} KB')

    try:
        print('[PYTHON CV] RUN: Lancement du pipeline d\'extraction...')
        result = run_pipeline(tmp_path)
        
        if 'error' in result:
            print(f'[PYTHON CV] WARN: Pipeline termine avec erreur: {result["error"]}')
        else:
            print(f'[PYTHON CV] OK: Extraction reussie!')
            print(f'[PYTHON CV]    Nom: {result.get("name", "N/A")}')
            print(f'[PYTHON CV]    Email: {result.get("contact", {}).get("email", "N/A")}')
            print(f'[PYTHON CV]    Experiences: {len(result.get("experience", []))}')

        return jsonify(result)
    except Exception as e:
        print(f'[PYTHON CV] ERROR: Exception: {str(e)}')
        return jsonify({'error': str(e)}), 500
    finally:
        os.unlink(tmp_path)
        print('[PYTHON CV] DEL: Fichier temporaire supprime')


if __name__ == '__main__':
    print('=' * 60)
    print('  CV Extractor Microservice')
    print('  Démarrage sur http://localhost:5001')
    print('  Endpoints: POST /extract, GET /health')
    print('=' * 60)
    app.run(host='0.0.0.0', port=5001, debug=True)