# 🔬 Benchmark: PostgreSQL vs Pinecone

Proiect de cercetare pentru compararea performanței între căutări relaționale (PostgreSQL LIKE) și căutări vectoriale (Pinecone).

## 📋 Cerințe Preliminare

### Software Necesar:
- **Python 3.8+** ([Download](https://www.python.org/downloads/))
- **PostgreSQL Server** (local sau cloud - AWS RDS, Azure Database, Supabase)
- **Cont Pinecone** (gratuit) - [Înregistrare](https://console.pinecone.io/)

## 🚀 Ghid de Instalare Pas cu Pas

### 1️⃣ Configurare Mediu Python

```powershell
# Creează mediu virtual
python -m venv venv

# Activează mediul virtual (Windows)
venv\Scripts\activate

# Instalează dependințele
pip install -r requirements.txt
```

### 2️⃣ Configurare PostgreSQL

#### Opțiunea A: PostgreSQL Local

1. Deschide pgAdmin sau conectează-te prin terminal: `psql -U postgres`
2. Creează o bază de date nouă:
```sql
CREATE DATABASE benchmark_db;
```

#### Opțiunea B: PostgreSQL în Cloud

1. Creează o instanță PostgreSQL pe AWS RDS, Azure Database, Supabase sau alt provider
2. Notează host-ul, portul, username-ul și parola
3. Creează o bază de date numită `benchmark_db`

### 3️⃣ Configurare Pinecone

1. **Creează cont gratuit**: [console.pinecone.io](https://console.pinecone.io/)

2. **Creează un Index nou**:
   - Click pe **"Create Index"**
   - **Name**: `benchmark-index`
   - **Dimensions**: `384` ⚠️ **IMPORTANT** (modelul all-MiniLM-L6-v2 folosește 384 dimensiuni)
   - **Metric**: `cosine`
   - **Cloud**: `AWS`
   - **Region**: `us-east-1` (sau orice altă regiune disponibilă pe planul gratuit)

3. **Copiază API Key**:
   - Mergi la **"API Keys"** în meniul lateral
   - Copiază API Key-ul afișat

### 4️⃣ Configurare Variabile de Mediu

1. Copiază fișierul template:
```powershell
copy .env.example .env
```

2. Editează `.env` cu valorile tale reale:
```env
# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_password
POSTGRES_DATABASE=benchmark_db

# Pinecone
PINECONE_API_KEY=your-api-key-here
```

## 🧪 Rulare Teste

### Test de Verificare (Smoke Test)

Înainte de a rula benchmark-ul complet, rulează un test rapid pentru a verifica că totul funcționează:

```powershell
python main.py
```

**Configurare pentru Smoke Test**:
- În `main.py`, linia 265, verifică că `SMOKE_TEST = True`
- Acest mod testează cu doar 10 și 50 de înregistrări
- Durată estimată: ~30 secunde

**Ce ar trebui să vezi**:
```PostgreSQL cu succes
✓ Conectat la Pinecone index 'benchmark-index'
✓ Tabel Postgre la Pinecone index 'benchmark-index'
✓ Tabel MySQL creat
🔬 BENCHMARK - Dataset Size: 10 produse
...
✓ Benchmark finalizat cu succes!
```

### Benchmark Complet

După ce smoke test-ul funcționează, poți rula benchmark-ul la scară largă:

1. Editează `main.py`:
```python
# Linia 265
SMOKE_TEST = False  # Schimbă din True în False
```

2. Opțional, ajustează dimensiunile dataset-ului:
```python
# Linia 273
DATASET_SIZES = [1000, 5000, 10000, 50000]  # Modifică după necesități
```

3. Rulează:
```powershell
python main.py
```

⚠️ **Atenție**: 
- Pentru 50,000 de înregistrări, execuția poate dura 5-15 minute
- Planul gratuit Pinecone are limite de rate (poate fi nevoie să aștepți între request-uri)
- Pentru 100,000+ înregistrări, ia în considerare un plan Pinecone plătit

## 📊 Interpretarea Rezultatelor

### Exemple de Rezultate Așteptate:

```
Dataset Size    PostgreSQL Insert    Pinecone Upsert    PostgreSQL Search    Pinecone Search
--------------------------------------------------------------------------------------------
1,000           0.234               2.145              0.0023               0.0015
5,000           1.123               8.567              0.0156               0.0018
10,000          2.456               16.234             0.0312               0.0019
50,000          12.789              78.456             0.1567               0.0021
```

### 🔍 Observații Cheie pentru Referat:

1. **Faza de Inserare**:
   - PostgreSQL este semnificativ **mai rapid** la inserare (operații simple)
   - Pinecone necesită timp pentru indexarea vectorilor în structura HNSW

2. **Faza de Căutare**:
   - La volume mici: diferențe nesemnificative
   - La volume mari (>10,000):
     - PostgreSQL LIKE devine **exponențial mai lent** (scanare liniară)
     - Pinecone rămâne **constant rapid** (căutare logaritmică)

3. **Punct de Echilibru (Tipping Point)**:
   - Sub ~5,000 înregistrări: PostgreSQL acceptabil pentru text search
   - Peste 10,000 înregistrări: Pinecone devine clar superior
   - Peste 100,000 înregistrări: diferența devine dramatică

## 📈 Export Rezultate pentru Grafice

### Pentru Excel:
1. Copiază tabelul final din terminal
2. Paste în Excel
3. Creează grafice:
   - **Grafic Linie**: Dataset Size (X) vs Timp Căutare (Y) - compară MySQL și Pinecone
   - **Grafic Bară**: Timpul de inserare pentru fiecare dimensiune

### Pentru Python (matplotlib):
```python
import matplotlib.pyplot as plt

sizes = [1000, 5000, 10000, 50000]
postgres_times = [0.0023, 0.0156, 0.0312, 0.1567]
pinecone_times = [0.0015, 0.0018, 0.0019, 0.0021]

plt.plot(sizes, postgres_times, label='PostgreSQL LIKE', marker='o')
plt.plot(sizes, pinecone_times, label='Pinecone Vector', marker='s')
plt.xlabel('Număr de Înregistrări')
plt.ylabel('Timp Căutare (secunde)')
plt.legend()
plt.title('Scalabilitate: PostgreSQL vs Pinecone')
plt.show()
```

## 🎯 Integrare n8n (Opțional)

Dacă vrei să arăți interogările live în n8n:

1. **Populare Date**: Rulează scriptul Python doar pentru inserare
2. **Interogare în n8n**:
   - Adaugă nod **Postgres**: Query `SELECT * FROM products WHERE description LIKE '%keyword%'`
   - Adaugă nod **Pinecone**: Query cu vector generat din keyword
   - Compară timpul de execuție în UI-ul n8n

## 🛠️ Troubleshooting

### Eroare: "password authentication failed for user"
- Verifică username și parola în `.env`
- Pentru PostgreSQL local: default user este `postgres`
- Testează conexiunea: `psql -U postgres -h localhost`

### Eroare: "database does not exist"
- Creează baza de date manual: `CREATE DATABASE benchmark_db;`

### Eroare: "Index not found in Pinecone"
- Verifică că numele indexului este exact `benchmark-index`
- Verifică că indexul are 384 dimensiuni

### Eroare: "Rate limit exceeded" (Pinecone)
- Planul gratuit are limite de request-uri/minut
- Adaugă `time.sleep(1)` între batch-uri în funcția `upsert_batch`

### Embedding-urile durează mult
- Prima rulare descarcă modelul `all-MiniLM-L6-v2` (~80MB)
- Rulările următoare vor fi mult mai rapide

## 📚 Structura Proiectului

```
CABD - Exemplu Practic/
├── main.py              # Script principal benchmark
├── requirements.txt     # Dependințe Python
├── .env                 # Configurație (NU comite în Git!)
├── .env.example         # Template configurație
└── README.md            # Acest fișier
```

## 🎓 Pentru Referat

### SPostgrețiuni Recomandate:

1. **Introducere**: Problema căutărilor la scară largă în baze de date
2. **Fundamentare Teoretică**: 
   - MySQL B-Tree vs Pinecone HNSW
   - Embeddings și similaritate vectorială
3. **Metodologie**: Descrie acest benchmark (date sintetice, dimensiuni, metrici)
4. **Rezultate**: Prezintă graficele generate
5. **Discuții**: Când se justifică fiecare tehnologie
6. **Concluzii**: Trade-offs între cost, complexitate și performanță

## 📝 Licență

Acest proiect este creat pentru scopuri educaționale.

## 👤 Autor

Proiect de cercetare - CABD (Concepte Avansate Baze de Date)
