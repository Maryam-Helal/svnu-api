import re
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from rdflib import Graph

NS = "https://example.org/semantic-university/"
P = f"PREFIX : <{NS}>\nPREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
g = Graph()
g.parse(Path(__file__).parent / "data" / "university_knowledge_graph.ttl")

app = FastAPI(title="SVU Faculty Knowledge Graph QA")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

NOT_FOUND_MSG = "لا توجد إجابة في قاعدة المعرفة لهذا السؤال."

class Ask(BaseModel):
    question: str
    faculty: str | None = None  # يقبله ويتجاهله (قد يرسله الـ Router)

def norm(s: str) -> str:
    s = re.sub(r"[ً-ٟـ]", "", s)
    s = re.sub("[أإآ]", "ا", s).replace("ى", "ي").replace("ة", "ه")
    s = re.sub(r"[؟?!.,،:]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()

def q(sparql):
    return list(g.query(P + sparql))

FACULTIES = [str(r[0]) for r in q("SELECT ?n WHERE{?f a :Faculty; rdfs:label ?n}")]
DEPTS = [(str(r[0]), str(r[1])) for r in q(
    "SELECT ?d ?f WHERE{?fa a :Faculty; rdfs:label ?f; :hasDepartment ?x. ?x rdfs:label ?d}")]
SPECS = [str(r[0]) for r in q("SELECT ?n WHERE{?s a :Specialization; rdfs:label ?n}")]
POS = {"استاذ مساعد": "أستاذ مساعد", "اساتذه مساعدين": "أستاذ مساعد", "مدرس مساعد": "مدرس مساعد",
       "مدرسين مساعدين": "مدرس مساعد", "معيد": "معيد", "معيدين": "معيد", "مدرس": "مدرس", "مدرسين": "مدرس",
       "استاذ": "أستاذ", "اساتذه": "أستاذ", "اساتذة": "أستاذ"}
STOP = set("""كم عدد من في ما هو هي هل اسماء اسم بريد البريد ايميل الايميل الالكتروني تخصص تخصصات
د دكتور الدكتور الدكتوره دكتوره استاذ الاستاذ عضو اعضاء هيئه التدريس هيئة قائمه قسم كليه كلية بقسم بكليه
اعرض اذكر لي لو سمحت ايه هما مين يعمل يعملون عند""".split())
STOP = {norm(w) for w in STOP}

def find_entity(nq, names):
    best = None
    for n in names:
        nn = norm(n)
        if nn in nq and (best is None or len(nn) > len(norm(best))):
            best = n
    return best

def find_dept(nq):
    best = None
    for d, f in DEPTS:
        nd = norm(d)
        if nd in nq and (best is None or len(nd) > len(norm(best[0]))):
            best = (d, f)
    return best

def esc(s): return s.replace("\\", "\\\\").replace('"', '\\"')

def people(where, limit=30):
    return q(f"""SELECT DISTINCT ?name ?pos ?email ?dept WHERE {{ ?m a :AcademicStaff; :nameArabic ?name .
      {where}
      OPTIONAL{{?m :academicTitle ?pos}} OPTIONAL{{?m :email ?email}}
      OPTIONAL{{?m :worksInDepartment/rdfs:label ?dept}} }} ORDER BY ?name""")

def fmt(rows, limit=30):
    out = [f"- {r[0]}" + (f" ({r[1]})" if r[1] else "") + (f" — {r[3]}" if r[3] else "") for r in rows[:limit]]
    more = f"\n... و{len(rows) - limit} آخرين" if len(rows) > limit else ""
    return "\n".join(out) + more

def answer(question: str):
    nq = norm(question)
    fac = find_entity(nq, FACULTIES)
    dep = find_dept(nq)
    spec = find_entity(nq, SPECS) if not (dep or fac) else None
    pos = next((v for k, v in sorted(POS.items(), key=lambda x: -len(x[0])) if norm(k) in nq), None)
    is_count = "كم" in nq.split() or "عدد" in nq
    wants_mail = any(w in nq for w in ["ايميل", "بريد", "email"])
    wants_spec = "تخصص" in nq and not dep and not fac

    # person lookup (email / specialization of a named person)
    if wants_mail or wants_spec or "مين" in nq:
        toks = [t for t in nq.split() if t not in STOP]
        if len(toks) >= 2 and not (dep or fac):
            cond = " ".join(f'FILTER(CONTAINS(REPLACE(REPLACE(STR(?name),"[أإآ]","ا"),"ى","ي"), "{esc(t)}"))' for t in toks)
            rows = q(f"""SELECT DISTINCT ?name ?email ?spec WHERE {{ ?m a :AcademicStaff; :nameArabic ?name .
              {cond} OPTIONAL{{?m :email ?email}} OPTIONAL{{?m :hasSpecialization/rdfs:label ?spec}} }} LIMIT 5""")
            if rows:
                lines = []
                for r in rows:
                    if wants_mail: lines.append(f"{r[0]}: {r[1] or 'لا يوجد بريد مسجل'}")
                    else: lines.append(f"{r[0]}: {r[2] or 'لا يوجد تخصص مسجل'}")
                return "\n".join(lines)

    cond = []
    if dep: cond.append(f'?m :worksInDepartment ?d. ?d rdfs:label ?dn. ?fa :hasDepartment ?d; rdfs:label ?fn. FILTER(STR(?dn)="{esc(dep[0])}" && STR(?fn)="{esc(dep[1])}")')
    elif fac: cond.append(f'?fa :hasStaffMember ?m; rdfs:label ?fn. FILTER(STR(?fn)="{esc(fac)}")')
    if spec: cond.append(f'?m :hasSpecialization/rdfs:label ?sn. FILTER(STR(?sn)="{esc(spec)}")')
    if pos: cond.append(f'?m :academicTitle ?pn. FILTER(STR(?pn)="{esc(pos)}")')

    if "قسام" in nq or ("اقسام" in nq):
        if fac:
            rows = q(f'SELECT ?n WHERE{{?f a :Faculty; rdfs:label ?fn; :hasDepartment/rdfs:label ?n. FILTER(STR(?fn)="{esc(fac)}")}} ORDER BY ?n')
            return f"أقسام {fac}:\n" + "\n".join(f"- {r[0]}" for r in rows) if rows else None
    if "كليات" in nq and not fac and not is_count:
        return "كليات الجامعة:\n" + "\n".join(f"- {f}" for f in sorted(FACULTIES))

    if is_count:
        if "كليات" in nq: return f"عدد الكليات: {len(FACULTIES)}"
        if "اقسام" in nq and not dep and not fac: return f"عدد الأقسام: {len(DEPTS)}"
        r = q(f"SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE{{?m a :AcademicStaff. {' '.join(cond)} }}")
        c = int(r[0][0])
        scope = " ".join(x for x in [pos and f"بوظيفة {pos}", dep and f"في {dep[0]} - {dep[1]}", (fac and not dep) and f"في {fac}", spec and f"تخصص {spec}"] if x)
        return f"العدد: {c}" + (f" ({scope})" if scope else " (إجمالي أعضاء هيئة التدريس)")

    if cond:
        rows = people(" ".join(cond))
        return fmt(rows) if rows else None
    return None

def _respond(question: str):
    a = answer(question)
    return {"answer": a if a is not None else NOT_FOUND_MSG}

@app.post("/ask")
def ask_post(body: Ask):
    return _respond(body.question)

@app.get("/ask")
def ask_get(question: str = Query(..., description="سؤال المستخدم")):
    return _respond(question)

@app.get("/")
def root():
    return {"status": "ok", "service": "SVU Faculty Knowledge Graph QA", "triples": len(g)}

@app.get("/health")
def health():
    return {"status": "ok", "triples": len(g)}
