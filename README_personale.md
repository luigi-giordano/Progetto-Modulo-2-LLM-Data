# Progetto Modulo 2 — il mio flusso logico

> Promemoria personale prima di scrivere codice: cosa fa ogni pezzo, in che ordine, e perché.

## Il quadro generale

Un solo file, `working/app.py`, mette in fila **tutto** quello che ho fatto nel Modulo 2:
`load → clean → chunk → embed → index → search → generate` + un blocco a parte per
l'estrazione fatture. Non c'è niente di nuovo da imparare: ogni funzione richiama
un modulo di `aikit/` già scritto e testato nelle lezioni precedenti.

## Setup (fatto una volta)

- `.venv` attivo, `pip install -r requirements.txt`
- `.env` con la chiave OpenAI (`cp .env.example .env`)
- Corpus in `dataset/mio_corpus/` → **oggi: riserva Lumen copiata** (3 file:
  `guida-smart-working.txt`, `manuale-lumadesk.txt`, `policy-resi-garanzia.txt`)
- Le fatture in `dataset/fatture_lumen/` sono fisse, non si toccano

## TODO 1 — `indicizza_corpus()`

**Obiettivo:** trasformare i file grezzi del corpus in chunk indicizzati nel vector DB.

Per **ogni file** in `CORPUS_DIR`:
1. `load(path)` → lista di `Document` (attenzione ai PDF multipagina: uniscono più `Document`)
2. Unire i testi dei `Document` in un'unica stringa
3. `clean(testo, pipeline_for(path))` → pulizia mirata all'estensione del file
4. `chunk_recursive(testo_pulito, CHUNK_SIZE)` → lista di pezzi
5. Accumulare `ids`, `testi`, `metadatas` (uno per ogni chunk, non per file)

Poi, **fuori dal loop, una volta sola**:
6. `embed(tutti_i_testi)` → un embedding per chunk
7. `vectorstore.crea_collection(COLLECTION_NAME)` → collection nuova (cancella se esiste)
8. `vectorstore.indicizza(collection, ids, testi, embeddings, metadatas)`
9. `print()` di quanti chunk sono stati indicizzati

**Fatto quando:** il numero di chunk stampato è coerente col numero di file caricati
(3 file → decine di chunk, non 3 e non migliaia).

## TODO 2 — `cerca_chunk(query, k)`

Riapre la collection già creata (`vectorstore.apri_collection`, **non** `crea_collection`:
altrimenti la cancello a ogni ricerca) e chiama `vectorstore.search(collection, query, k)`.
Quasi identico a Modulo 2 · Lezione 11.

**Fatto quando:** su una query di prova tornano `k` risultati, ciascuno con `id`, `testo`, `score`.

## TODO 3 — `genera_risposta(query, chunks)`

Il prompt RAG di Lezione 11 (chunk marcati con la loro fonte, risposta richiesta *solo*
sui documenti, rifiuto esplicito se l'informazione non c'è), ma invece di testo libero uso
`client.responses.parse(text_format=RispostaRAG)` (structured output, Lezione 13).

**Fatto quando:**
- domanda dentro il corpus → `trovato=True`, `fonti` punta a un id di chunk reale
- domanda fuori corpus → `trovato=False`, nessuna invenzione

## TODO 4 — `estrai_fattura(path)`

Leggo il file fattura, chiamo `client.responses.parse(text_format=Fattura)` con lo schema
già definito in cima al file (non lo riscrivo).

**Fatto quando:** sulla fattura senza sconto, `sconto` e `note` tornano `None`, non un
valore inventato dal modello.

## Prima di lanciare `python working/app.py`

- [ ] Riempire `QUERY_DI_PROVA` in fondo al file con 2-3 domande sul corpus
- [ ] Verificare che `dataset/mio_corpus/` non sia vuoto
- [ ] Girare da dentro `scripts/`, non da `working/`

## Checklist di avanzamento

- [x] TODO 1 — `indicizza_corpus()` → 45 chunk da 3 file
- [x] TODO 2 — `cerca_chunk()` → retrieval con score coerenti
- [x] TODO 3 — `genera_risposta()` → grounding verificato (in-corpus / fuori corpus)
- [x] TODO 4 — `estrai_fattura()` → sconto/note a None quando assenti, mai inventati
- [x] Demo: chatbot interattivo testato (in-corpus + fuori corpus) + estrazione delle 3 fatture Lumen

## Extra — chatbot interattivo

Al posto di `QUERY_DI_PROVA` fisso, `working/app.py` ora ha una funzione `chat()`
(loop `while True` con `input()`) che sostituisce il blocco statico nel
`if __name__ == "__main__":`. Riusa `cerca_chunk` + `genera_risposta` così come
sono, nessuna duplicazione di logica. `K` è stata spostata dal blocco finale
alle costanti in cima al file, per essere visibile anche dentro `chat()`.

**Progetto consegnabile: pipeline completa `load → clean → chunk → embed →
index → search → generate (structured) → estrazione fatture`, più chatbot
interattivo sul corpus.**

Nota — streaming valutato e scartato (consapevolmente)

La L15 (LAB 4) mostra lo streaming vero (stream=True, ciclo su chunk.delta.content), ma su testo libero con la Chat Completions API. Il nostro genera_risposta() usa invece client.responses.parse(text_format= RispostaRAG): un output strutturato, non testo libero. Streammare un JSON parziale non è leggibile a schermo (arriverebbero frammenti tipo {"risp, osta": "P...), e comunque fonti/trovato sono disponibili solo a fine generazione, non progressivamente.

Decisione presa: teniamo l'output strutturato intero (niente streaming), perché per questo progetto grounding e fonti verificabili contano più dell'effetto "macchina da scrivere". Se in futuro serve streaming vero, la strada è: o tornare a testo libero (perdendo fonti/trovato strutturati), o usare l'evento di streaming della Responses API che espone i delta del solo campo risposta mentre fonti/trovato restano "in sospeso" fino alla fine — più complesso, da valutare se davvero serve in produzione.
