# SVU Faculty Knowledge Graph QA — FastAPI (API only)

خدمة FastAPI بدون واجهة، تجيب عن أسئلة عربية حول أعضاء هيئة التدريس باستخدام rdflib / SPARQL على `data/university_knowledge_graph.ttl`.

## التشغيل
```bash
pip install -r requirements.txt
uvicorn api:app --host 0.0.0.0 --port 8002
```

## الـ Endpoints
| Method | Path | الوصف |
|---|---|---|
| GET | `/health` | نفس الفحص |
| GET | `/` | فحص أن السيرفر يعمل (يرجع عدد الـ triples) |
| POST | `/ask` | Body: `{"question": "..."}` → `{"answer": "..."}` |
| GET | `/ask?question=...` | نفس الوظيفة (خيار احتياطي) |

CORS مفعّل لكل الأصول (`*`).

```bash
curl -X POST http://127.0.0.1:8002/ask -H "Content-Type: application/json" \
  -d '{"question": "كم عدد الكليات؟"}'
```

عند عدم وجود إجابة يرجع `{"answer": "لا توجد إجابة في قاعدة المعرفة لهذا السؤال."}` بكود HTTP 200.
