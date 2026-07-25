"""app.py — Progetto Modulo 2: tutta la pipeline, sul vostro corpus.

Un solo file per tutta la giornata (Modulo 2 · Lezione 15). Non c'è niente di
concettualmente nuovo: ogni funzione qui sotto riusa una lezione già fatta.
Mettete i vostri documenti in dataset/mio_corpus/ (o copiate lì la riserva
Lumen, dataset/riserva_lumen/, se non avete nulla di pronto) e scrivete le
quattro funzioni sotto.

    python working/app.py
"""

import sys
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS / "scaffolding"))

from dotenv import load_dotenv  # noqa: E402
from openai import OpenAI  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from aikit.loaders import load  # noqa: E402 — Modulo 2 · Lezione 4
from aikit.clean import clean, pipeline_for  # noqa: E402 — Modulo 2 · Lezione 5
from aikit.chunk import chunk_recursive  # noqa: E402 — Modulo 2 · Lezione 10
from aikit.embeddings import embed  # noqa: E402 — Modulo 2 · Lezione 7
from aikit import vectorstore  # noqa: E402 — Modulo 2 · Lezione 9

load_dotenv()

MODELLO = "gpt-4o-mini"
client = OpenAI()

CORPUS_DIR = SCRIPTS / "dataset" / "mio_corpus"  # <- i vostri file (o la riserva Lumen)
COLLECTION_NAME = "progetto_finale"
CHUNK_SIZE = 500
K = 4  # numero di chunk recuperati per query

FATTURE_DIR = SCRIPTS / "dataset" / "fatture_lumen"  # fisse, uguali per tutti


class RispostaRAG(BaseModel):
    """La risposta strutturata: testo, fonti citate, se è stata trovata nei documenti."""

    risposta: str
    fonti: list[str]
    trovato: bool


class RigaFattura(BaseModel):
    prodotto: str
    quantita: int
    prezzo_unitario: float


class Fattura(BaseModel):
    """Stesso schema di Modulo 2 · Lezione 14 — non si riscrive, si riusa."""

    numero: str
    data: str
    cliente: str
    righe: list[RigaFattura]
    imponibile: float
    iva: float
    sconto: float | None = None
    totale: float
    note: str | None = None


# --------------------------------------------------------------- TODO 1
def indicizza_corpus():
    """load + clean + chunk + embed + index su tutti i file di CORPUS_DIR.

    Per ogni file: aikit.loaders.load() (attenzione: restituisce list[Document]
    — solo i PDF multipagina ne restituiscono più di uno, unite i testi prima
    di pulire; gli altri formati ne restituiscono già uno solo, ma unire va
    bene comunque), poi aikit.clean.clean() con la pipeline di
    aikit.clean.pipeline_for(), poi aikit.chunk.chunk_recursive(), poi
    aikit.embeddings.embed(), infine upsert in una collection nuova con
    vectorstore.crea_collection() (che cancella e ricrea) +
    vectorstore.indicizza() (ids, testi, embeddings, metadatas).

    Fatto quando (osservabile): la funzione stampa quanti chunk ha
    indicizzato, un numero coerente col numero di file caricati.
    """
    # Carica i file nel corpus e crea la collection
    file_paths = sorted(CORPUS_DIR.glob("*"))
    collection = vectorstore.crea_collection(COLLECTION_NAME)
    totale_chunk = 0

    for path in file_paths:
        # Carica il documento
        documenti = load(str(path))

        # Unisci i testi dei documenti in un unico testo
        testo_unito = "\n".join(doc.text for doc in documenti)

        # Pulisci il testo
        pipeline = pipeline_for(str(path))
        testo_pulito = clean(testo_unito, pipeline)

        # Chunking del testo pulito
        chunks = chunk_recursive(testo_pulito, CHUNK_SIZE)

        # Embedding dei chunk
        embeddings = embed(chunks)

        # Indicizzazione dei chunk nella collection
        vectorstore.indicizza(
            collection,
            ids=[f"{path.stem}_{i}" for i in range(len(chunks))],
            testi=chunks,
            embeddings=embeddings,
            metadatas=[{"source": str(path)}] * len(chunks),
        )
        totale_chunk += len(chunks)

    print(f"Indicizzati {totale_chunk} chunk da {len(file_paths)} file.")


# --------------------------------------------------------------- TODO 2
def cerca_chunk(query, k=4):
    """I k chunk più pertinenti dalla collection COLLECTION_NAME.

    Riuso quasi identico di Modulo 2 · Lezione 11 (vectorstore.apri_collection
    + vectorstore.search): cambia solo il nome della collection.
    """
    collection = vectorstore.apri_collection(COLLECTION_NAME)
    return vectorstore.search(collection, query, k)


# --------------------------------------------------------------- TODO 3
def genera_risposta(query, chunks):
    """Il prompt RAG di Modulo 2 · Lezione 11 (non ri-spiegato: chunk marcati
    con la loro fonte, risposta chiesta SOLO sui documenti, rifiuto esplicito
    se l'informazione non c'è), chiamato con structured outputs (Modulo 2 ·
    Lezione 13, client.responses.parse con text_format) invece di restituire
    testo libero. Restituisce un oggetto RispostaRAG.

    Fatto quando: su una domanda nel corpus, `trovato=True` e `fonti` punta a
    un chunk esistente; su una domanda fuori corpus, `trovato=False` col
    rifiuto pulito, senza inventare.
    """
    documenti_testo = "\n\n".join(f"[{c['id']}] {c['testo']}" for c in chunks)
    istruzioni = (
        "Rispondi alla domanda usando solo le informazioni contenute nei documenti forniti. "
        "Ogni documento è preceduto dal suo id tra parentesi quadre: cita quell'id nel campo 'fonti'. "
        "Se l'informazione richiesta non è presente nei documenti, imposta trovato=False "
        "e dillo esplicitamente nella risposta, senza inventare nulla."
    )
    risposta = client.responses.parse(
        model=MODELLO,
        instructions=istruzioni,
        input=f"Domanda: {query}\n\nDocumenti:\n{documenti_testo}",
        text_format=RispostaRAG,
    )
    return risposta.output_parsed


# --------------------------------------------------------------- TODO 4
def estrai_fattura(path):
    """Schema Fattura di Modulo 2 · Lezione 14 (sopra), riusato tale e quale:
    lettura diretta del file + client.responses.parse(text_format=Fattura).

    Fatto quando: sulla fattura senza sconto, sconto/note tornano None, non
    un valore inventato.
    """
    testo = Path(path).read_text(encoding="utf-8")
    risposta = client.responses.parse(
        model=MODELLO,
        instructions="Estrai i dati strutturati dalla fattura. Se un campo non è presente nel testo, lascialo vuoto/None: non inventare valori.",
        input=testo,
        text_format=Fattura,
    )
    return risposta.output_parsed


def chat():
    print("Chatbot pronto. Scrivi 'exit' per uscire.\n")
    try:
        while True:
            query = input("Tu: ").strip()
            if query.lower() in ("exit", "quit", "esci"):
                break
            chunks = cerca_chunk(query, K)
            risposta = genera_risposta(query, chunks)
            print(f"Bot: {risposta.risposta}")
            if risposta.fonti:
                fonti_pulite = [f.strip("[]") for f in risposta.fonti]
                print(f"     (fonti: {', '.join(fonti_pulite)})")
    except KeyboardInterrupt:
        print("\nChat interrotta.")


if __name__ == "__main__":
    indicizza_corpus()
    chat()

    print("\n--- estrazione fatture Lumen ---")
    for percorso in sorted(FATTURE_DIR.glob("*.txt")):
        print(f"\n=== {percorso.name}")
        print(estrai_fattura(percorso))
