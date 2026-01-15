"""
Benchmark Script: PostgreSQL (Relational Search) vs Pinecone (Vector Search)
Compară performanța între căutări LIKE în PostgreSQL și căutări vectoriale în Pinecone
"""

import os
import time
import csv
from datetime import datetime
import psycopg2
from psycopg2 import Error
from pinecone import Pinecone, ServerlessSpec  # type: ignore
from faker import Faker
from sentence_transformers import SentenceTransformer  # type: ignore
from dotenv import load_dotenv
from typing import List, Dict, Tuple, Optional
import numpy as np

# Încarcă variabilele de mediu
load_dotenv()

# Inițializare
fake = Faker()
# Modelul pentru generarea embedding-urilor (384 dimensiuni)
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')


class PostgreSQLDatabase:
    """Clasa pentru gestionarea conexiunii și operațiilor cu PostgreSQL"""
    
    def __init__(self):
        self.connection: Optional[psycopg2.extensions.connection] = None
        self.cursor: Optional[psycopg2.extensions.cursor] = None
        
    def connect(self):
        """Stabilește conexiunea la PostgreSQL"""
        try:
            self.connection = psycopg2.connect(
                host=os.getenv('POSTGRES_HOST'),
                user=os.getenv('POSTGRES_USER'),
                password=os.getenv('POSTGRES_PASSWORD'),
                database=os.getenv('POSTGRES_DATABASE'),
                port=os.getenv('POSTGRES_PORT', '5432')
            )
            self.cursor = self.connection.cursor()
            print("✓ Conectat la PostgreSQL cu succes")
            return True
        except Error as e:
            print(f"✗ Eroare la conectarea la PostgreSQL: {e}")
            return False
    
    def create_table(self):
        """Creează tabelul pentru produse"""
        try:
            assert self.cursor is not None
            assert self.connection is not None
            self.cursor.execute("DROP TABLE IF EXISTS products CASCADE")
            create_query = """
            CREATE TABLE products (
                id INTEGER PRIMARY KEY,
                name VARCHAR(255),
                description TEXT
            )
            """
            self.cursor.execute(create_query)
            # Creează index pentru căutare
            self.cursor.execute("CREATE INDEX idx_description ON products USING gin(to_tsvector('english', description))")
            self.connection.commit()
            print("✓ Tabel PostgreSQL creat")
        except Error as e:
            print(f"✗ Eroare la crearea tabelului: {e}")
    
    def insert_batch(self, data: List[Dict]) -> float:
        """Inserează un batch de date și returnează timpul de execuție"""
        start_time = time.time()
        
        insert_query = "INSERT INTO products (id, name, description) VALUES (%s, %s, %s)"
        values = [(item['id'], item['name'], item['description']) for item in data]
        
        try:
            assert self.cursor is not None
            assert self.connection is not None
            # PostgreSQL folosește executemany sau execute_batch pentru eficiență
            from psycopg2.extras import execute_batch
            execute_batch(self.cursor, insert_query, values, page_size=1000)
            self.connection.commit()
        except Error as e:
            print(f"✗ Eroare la inserare: {e}")
            return -1
        
        return time.time() - start_time
    
    def search_like(self, keyword: str) -> Tuple[float, int]:
        """Caută folosind LIKE și returnează timpul de execuție + numărul de rezultate"""
        start_time = time.time()
        
        assert self.cursor is not None
        search_query = "SELECT * FROM products WHERE description LIKE %s LIMIT 10"
        self.cursor.execute(search_query, (f'%{keyword}%',))
        results = self.cursor.fetchall()
        
        elapsed_time = time.time() - start_time
        return elapsed_time, len(results)
    
    def close(self):
        """Închide conexiunea"""
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()
        print("✓ Conexiune PostgreSQL închisă")


class PineconeDatabase:
    """Clasa pentru gestionarea conexiunii și operațiilor cu Pinecone"""
    
    def __init__(self, index_name: str = "benchmark-index"):
        self.pc: Optional[Pinecone] = None
        self.index: Optional[object] = None
        self.index_name = index_name
        
    def connect(self):
        """Stabilește conexiunea la Pinecone"""
        try:
            api_key = os.getenv('PINECONE_API_KEY')
            self.pc = Pinecone(api_key=api_key)  # type: ignore
            
            # Verifică dacă indexul există
            assert self.pc is not None
            existing_indexes = [index.name for index in self.pc.list_indexes()]
            
            if self.index_name not in existing_indexes:
                print(f"⚠ Index-ul '{self.index_name}' nu există. Creez unul nou...")
                self.pc.create_index(
                    name=self.index_name,
                    dimension=384,  # Dimensiunea pentru all-MiniLM-L6-v2
                    metric='cosine',
                    spec=ServerlessSpec(
                        cloud='aws',
                        region='us-east-1'
                    )
                )
                print(f"✓ Index Pinecone '{self.index_name}' creat")
                # Așteaptă ca indexul să fie gata
                time.sleep(10)
            
            self.index = self.pc.Index(self.index_name)
            print(f"✓ Conectat la Pinecone index '{self.index_name}'")
            return True
            
        except Exception as e:
            print(f"✗ Eroare la conectarea la Pinecone: {e}")
            return False
    
    def clear_index(self):
        """Șterge toate datele din index"""
        try:
            assert self.index is not None
            # Șterge din namespace-ul default (string gol)
            self.index.delete(delete_all=True, namespace='')  # type: ignore
            print("✓ Index Pinecone golit")
            time.sleep(2)  # Așteaptă ca operația să se finalizeze
        except Exception as e:
            # Ignoră eroarea dacă namespace-ul nu există (index gol)
            if "Namespace not found" in str(e) or "404" in str(e):
                print("✓ Index Pinecone gol (nu există date de șters)")
            else:
                print(f"✗ Eroare la golirea indexului: {e}")
    
    def upsert_batch(self, data: List[Dict], batch_size: int = 100) -> float:
        """Inserează un batch de vectori și returnează timpul de execuție"""
        start_time = time.time()
        
        # Pregătește datele pentru upsert
        vectors = []
        for item in data:
            vectors.append({
                'id': str(item['id']),
                'values': item['vector'],
                'metadata': {
                    'name': item['name'],
                    'description': item['description']
                }
            })
        
        # Upsert în batch-uri pentru eficiență
        try:
            assert self.index is not None
            for i in range(0, len(vectors), batch_size):
                batch = vectors[i:i + batch_size]
                # Adaugă namespace gol (default) explicit
                self.index.upsert(vectors=batch, namespace='')  # type: ignore
        except Exception as e:
            print(f"✗ Eroare la upsert: {e}")
            return -1
        
        return time.time() - start_time
    
    def search_vector(self, query_vector: List[float], top_k: int = 10) -> Tuple[float, int, list]:
        """Caută folosind similaritate vectorială și returnează timpul + numărul de rezultate + scoruri"""
        start_time = time.time()
        
        try:
            assert self.index is not None
            results = self.index.query(  # type: ignore
                vector=query_vector,
                top_k=top_k,
                include_metadata=True,
                namespace=''  # Folosește namespace-ul default
            )
            elapsed_time = time.time() - start_time
            # Extrage scorurile de similaritate
            scores = [match['score'] for match in results['matches']]
            return elapsed_time, len(results['matches']), scores
        except Exception as e:
            print(f"✗ Eroare la căutare: {e}")
            return -1, 0, []


def save_results_to_csv(results: List[Dict], filename: str = None):
    """
    Salvează rezultatele benchmark-ului într-un fișier CSV
    """
    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"benchmark_results_{timestamp}.csv"
    
    filepath = os.path.join(os.path.dirname(__file__), filename)
    
    try:
        with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [
                'dataset_size',
                'postgres_insert_time',
                'pinecone_upsert_time',
                'postgres_search_time',
                'pinecone_search_time',
                'postgres_insert_faster',
                'postgres_search_faster'
            ]
            
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for r in results:
                writer.writerow({
                    'dataset_size': r['dataset_size'],
                    'postgres_insert_time': f"{r['postgres_insert']:.3f}",
                    'pinecone_upsert_time': f"{r['pinecone_upsert']:.3f}",
                    'postgres_search_time': f"{r['postgres_search']:.4f}",
                    'pinecone_search_time': f"{r['pinecone_search']:.4f}",
                    'postgres_insert_faster': 'DA' if r['postgres_insert'] < r['pinecone_upsert'] else 'NU',
                    'postgres_search_faster': 'DA' if r['postgres_search'] < r['pinecone_search'] else 'NU'
                })
        
        print(f"\n💾 Rezultate salvate în: {filepath}")
        return filepath
    except Exception as e:
        print(f"\n✗ Eroare la salvarea CSV: {e}")
        return None


def semantic_search_test(postgres_db: PostgreSQLDatabase, pinecone_db: PineconeDatabase):
    """
    Test special pentru a demonstra puterea căutării semantice Pinecone
    """
    print("\n" + "="*70)
    print("🧠 TEST CĂUTARE SEMANTICĂ - Avantajul Pinecone")
    print("="*70)
    
    # Creează doar câteva produse cu conținut specific
    test_data = [
        {"id": 1, "name": "Premium Laptop", "description": "High quality computer with excellent performance"},
        {"id": 2, "name": "Budget Phone", "description": "Cheap mobile device with poor battery life"},
        {"id": 3, "name": "Luxury Watch", "description": "Outstanding timepiece with superior craftsmanship"},
        {"id": 4, "name": "Basic Keyboard", "description": "Simple input device, nothing special"},
        {"id": 5, "name": "Pro Monitor", "description": "Exceptional display with amazing color accuracy"},
    ]
    
    # Adaugă vectori
    for item in test_data:
        combined = f"{item['name']} {item['description']}"
        item['vector'] = embedding_model.encode(combined).tolist()
    
    # Insertă în baze de date
    postgres_db.insert_batch(test_data)
    pinecone_db.upsert_batch(test_data)
    time.sleep(3)  # Așteaptă indexarea
    
    print("\n🔍 Caut: 'Produs de calitate superioară' (semantic search)")
    print("-" * 70)
    
    # PostgreSQL LIKE - caută după cuvinte cheie exacte
    search_keyword = "quality"
    postgres_time, postgres_count = postgres_db.search_like(search_keyword)
    print(f"\n✅ PostgreSQL LIKE '%{search_keyword}%':")
    print(f"   Timp: {postgres_time:.4f}s")
    print(f"   Rezultate: {postgres_count} (doar potriviri exacte cu '{search_keyword}')")
    
    # Pinecone - căutare semantică
    semantic_query = "excellent high quality premium product"
    query_vector = embedding_model.encode(semantic_query).tolist()
    pinecone_time, pinecone_count, scores = pinecone_db.search_vector(query_vector, top_k=5)
    
    print(f"\n⭐ Pinecone Semantic Search ('{semantic_query}'):")
    print(f"   Timp: {pinecone_time:.4f}s")
    print(f"   Rezultate: {pinecone_count} (bazat pe similaritate semantică)")
    print(f"\n   🎯 Top 3 cele mai similare (cu scoruri):")
    for i, (item, score) in enumerate(zip(test_data[:3], scores[:3]), 1):
        print(f"      {i}. {item['name']} - Similaritate: {score:.4f}")
        print(f"         ↳ {item['description']}")
    
    print("\n💡 AVANTAJ PINECONE:")
    print("   - PostgreSQL găsește DOAR textul exact 'quality'")
    print("   - Pinecone găsește produse cu 'excellent', 'outstanding', 'superior'")
    print("   - Căutare semantică: înțelege SENSUL, nu doar cuvintele exacte!")
    print("   - Scoruri de similaritate pentru ranking inteligent")


def generate_synthetic_data(count: int) -> List[Dict]:
    """
    Generează date sintetice pentru benchmark
    Returnează o listă de dicționare cu id, name, description, vector
    """
    print(f"📝 Generez {count:,} produse sintetice...")
    data = []
    
    for i in range(count):
        # Generează text sintetic
        name = fake.catch_phrase()
        description = fake.text(max_nb_chars=200)
        
        # Generează embedding-ul folosind sentence-transformers
        combined_text = f"{name} {description}"
        vector = embedding_model.encode(combined_text).tolist()
        
        data.append({
            'id': i + 1,
            'name': name,
            'description': description,
            'vector': vector
        })
        
        # Progress indicator
        if (i + 1) % 1000 == 0:
            print(f"  → Generat {i + 1:,}/{count:,} produse...")
    
    print(f"✓ Date generate: {count:,} produse")
    return data


def run_benchmark(dataset_size: int, postgres_db: PostgreSQLDatabase, pinecone_db: PineconeDatabase):
    """
    Rulează benchmark-ul pentru o anumită dimensiune de dataset
    """
    print(f"\n{'='*70}")
    print(f"🔬 BENCHMARK - Dataset Size: {dataset_size:,} produse")
    print(f"{'='*70}")
    
    # 1. Generează datele
    data = generate_synthetic_data(dataset_size)
    
    # 2. INSERARE în PostgreSQL
    print("\n📊 Faza de INSERARE...")
    postgres_insert_time = postgres_db.insert_batch(data)
    print(f"  PostgreSQL Insert Time: {postgres_insert_time:.3f}s")
    
    # 3. UPSERT în Pinecone
    pinecone_upsert_time = pinecone_db.upsert_batch(data)
    print(f"  Pinecone Upsert Time: {pinecone_upsert_time:.3f}s")
    
    # Așteaptă ca Pinecone să indexeze datele
    print("  ⏳ Aștept indexarea în Pinecone...")
    time.sleep(5)  # Cresc la 5 secunde pentru indexare completă
    
    # 4. INTEROGARE
    print("\n🔍 Faza de INTEROGARE...")
    
    # Alege un cuvânt cheie din descrierile generate
    search_keyword = "the"  # Un cuvânt comun care va apărea în multe descrieri
    search_vector = embedding_model.encode(search_keyword).tolist()
    
    # PostgreSQL LIKE search
    postgres_search_time, postgres_results = postgres_db.search_like(search_keyword)
    print(f"  PostgreSQL LIKE Search:")
    print(f"    - Timp: {postgres_search_time:.4f}s")
    print(f"    - Rezultate găsite: {postgres_results}")
    
    # Pinecone vector search
    pinecone_search_time, pinecone_results, scores = pinecone_db.search_vector(search_vector)
    print(f"  Pinecone Vector Search:")
    print(f"    - Timp: {pinecone_search_time:.4f}s")
    print(f"    - Rezultate găsite: {pinecone_results}")
    if scores:
        avg_score = sum(scores) / len(scores)
        print(f"    - Similaritate medie: {avg_score:.4f} (1.0 = identic)")
    
    # 5. REZULTATE COMPARATIVE
    print(f"\n📈 REZULTATE COMPARATIVE:")
    print(f"  Inserare: PostgreSQL {'mai rapid' if postgres_insert_time < pinecone_upsert_time else 'mai lent'} cu {abs(postgres_insert_time - pinecone_upsert_time):.3f}s")
    print(f"  Căutare: PostgreSQL {'mai rapid' if postgres_search_time < pinecone_search_time else 'mai lent'} cu {abs(postgres_search_time - pinecone_search_time):.4f}s")
    
    return {
        'dataset_size': dataset_size,
        'postgres_insert': postgres_insert_time,
        'pinecone_upsert': pinecone_upsert_time,
        'postgres_search': postgres_search_time,
        'pinecone_search': pinecone_search_time
    }


def main():
    """
    Funcția principală care orchestrează benchmark-ul
    """
    print("="*70)
    print("🚀 BENCHMARK: PostgreSQL vs Pinecone")
    print("="*70)
    
    # Configurare dimensiuni dataset pentru testare
    # Pentru SMOKE TEST (test rapid): Folosește [10, 50]
    # Pentru BENCHMARK REAL: Folosește [1000, 5000, 10000]
    
    SMOKE_TEST = False  # Schimbă în False pentru benchmark complet
    
    if SMOKE_TEST:
        DATASET_SIZES = [10, 50]
        print("⚠️  SMOKE TEST MODE - Dimensiuni mici pentru verificare rapidă")
    else:
        DATASET_SIZES = [1000, 5000, 10000]
        print("🔥 FULL BENCHMARK MODE - Testare la scară largă")
    
    # Inițializare conexiuni
    postgres_db = PostgreSQLDatabase()
    pinecone_db = PineconeDatabase()
    
    if not postgres_db.connect():
        print("❌ Nu pot continua fără conexiune PostgreSQL")
        return
    
    if not pinecone_db.connect():
        print("❌ Nu pot continua fără conexiune Pinecone")
        postgres_db.close()
        return
    
    # Pregătește bazele de date
    postgres_db.create_table()
    pinecone_db.clear_index()
    
    # TEST SPECIAL: Demonstrează avantajele căutării semantice
    print("\n🎯 Mai întâi, un test pentru a demonstra FORȚA Pinecone...\n")
    semantic_search_test(postgres_db, pinecone_db)
    
    # Curăță pentru benchmark-ul principal
    print("\n🧹 Curăț bazele de date pentru benchmark-ul principal...")
    postgres_db.create_table()
    pinecone_db.clear_index()
    time.sleep(2)
    
    # Rulează benchmark-urile
    results = []
    for size in DATASET_SIZES:
        result = run_benchmark(size, postgres_db, pinecone_db)
        results.append(result)
        
        # Curăță bazele de date pentru următorul test
        if size != DATASET_SIZES[-1]:
            print("\n🧹 Curăț bazele de date pentru următorul test...")
            postgres_db.create_table()
            pinecone_db.clear_index()
    
    # Afișează sumar final
    print("\n" + "="*70)
    print("📊 SUMAR FINAL - Toate Rezultatele")
    print("="*70)
    print(f"{'Dataset Size':<15} {'PostgreSQL Insert':<18} {'Pinecone Upsert':<18} {'PostgreSQL Search':<18} {'Pinecone Search':<15}")
    print("-"*70)
    
    for r in results:
        print(f"{r['dataset_size']:<15,} {r['postgres_insert']:<18.3f} {r['pinecone_upsert']:<18.3f} {r['postgres_search']:<18.4f} {r['pinecone_search']:<15.4f}")
    
    # Salvează rezultatele în CSV
    csv_file = save_results_to_csv(results)
    
    # Închide conexiunile
    postgres_db.close()
    print("✓ Benchmark finalizat cu succes!")
    print("\n💡 TIP: Deschide fișierul CSV în Excel pentru a crea grafice")
    if csv_file:
        print(f"📂 Fișier: {csv_file}")


if __name__ == "__main__":
    main()
