# Arquitectura

Cómo se organiza rag-notas: qué piezas hay, cómo se comunican y qué camino sigue una pregunta. La lista corta de piezas está en el [README](../README.md#arquitectura).

## Piezas

Cómo encajan las piezas (las flechas rojas discontinuas son lo que sale de nuestra red, y solo llevan fragmentos públicos):

```mermaid
flowchart LR
    nav["Navegador"]
    asis["Asistente MCP<br/>(modelo externo)"]
    groq["Groq<br/>(externo, opcional)"]
    pages["GitHub Pages<br/>demo grabada"]

    subgraph red["Nuestra red (aquí está lo restringido)"]
        nginx["nginx<br/>Angular + CSP"]
        api["api.py<br/>acceso: público"]
        mcp["mcp_server.py<br/>acceso: público"]
        cli["CLI<br/>acceso a elegir"]
        serv["servicio.py<br/>comprobaciones"]
        resp["grafo.py o<br/>generate.py"]
        ret["retrieve.buscar<br/>Chroma + reranker"]
        ollama["Ollama<br/>(local)"]
    end

    nav --> nginx -- "/api/" --> api
    asis -- stdio --> mcp
    api & mcp -.- serv
    api & mcp --> resp
    api & mcp --> ret
    cli --> resp
    resp --> ret
    resp --> ollama
    resp -- "solo público" --> groq
    api -- "solo público" --> nav
    mcp -- "solo público" --> asis
    api -. "grabar_demo.py" .-> pages

    linkStyle 12,13,14 stroke:#b3261e,stroke-width:2px,stroke-dasharray:5
```

- **Dos puertas con acceso fijo a lo público:** la API y el servidor MCP llaman directamente a `retrieve.buscar`, `grafo.responder` y `generate.responder`, siempre con `config.ACCESO_POR_DEFECTO`. Las dos usan `servicio.py` para las comprobaciones comunes. Solo la línea de comandos puede pedir `--acceso=publico,restringido`.
- **Lo restringido nunca cruza la línea roja.** Antes de enviar fragmentos a un LLM externo (Groq), `config.comprobar_envio` falla en cerrado si alguno no es público. Antes de devolver nada al navegador o al asistente MCP, `servicio.comprobar_salida` hace la misma comprobación. Ollama cuenta como proveedor local (`PROVEEDORES_LOCALES`): se da por hecho que corre en la propia red.
- **Docker:** nginx y la API van en contenedores, en una red interna de compose. La API no publica puertos, y Chroma va embebido en su proceso, con la colección y los modelos en volúmenes. El servicio `ollama` del compose es opcional (perfil `ollama`); si no se usa, `OLLAMA_URL` (en `.env`) apunta a otro Ollama de la red. El servidor MCP corre fuera de Docker, con su `chroma/` local.

El grafo:

```mermaid
graph TD;
	__start__([<p>__start__</p>]):::first
	decidir(decidir)
	responder_directo(responder_directo)
	recuperar(recuperar)
	evaluar(evaluar)
	reescribir(reescribir)
	generar(generar)
	sin_respuesta(sin_respuesta)
	__end__([<p>__end__</p>]):::last
	__start__ --> decidir;
	decidir -.-> recuperar;
	decidir -.-> responder_directo;
	evaluar -.-> generar;
	evaluar -.-> reescribir;
	evaluar -.-> sin_respuesta;
	recuperar --> evaluar;
	reescribir --> recuperar;
	generar --> __end__;
	responder_directo --> __end__;
	sin_respuesta --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

Diagrama generado con `app.get_graph().draw_mermaid()` (`python scripts/dibujar_grafo.py`, también en [`grafo.md`](grafo.md)). Las flechas discontinuas son aristas condicionales.

## Componentes

- **`ingest.py`**: lee los Markdown de `data/` con su frontmatter, los trocea (por cabeceras y después en fragmentos de 800 caracteres) y guarda en Chroma (`chroma/`, colección `docs`) cada fragmento con su embedding y sus metadatos, entre ellos `confidencialidad`. Borra y vuelve a crear la colección en cada ejecución.
- **`retrieve.py`** (`buscar`): búsqueda vectorial en Chroma, filtrada por nivel de acceso con `where`, con la híbrida (BM25 + RRF) opcional, y reranker sobre 25 candidatos.
- **`generate.py`**: el pipeline directo (`responder`). Construye el prompt con los fragmentos delimitados, llama al LLM y valida la salida (`validar_salida`: cita válida o "No lo tengo").
- **`grafo.py`**: el grafo de LangGraph (`responder`). Reutiliza la búsqueda, el prompt y la validación de `generate.py`, recibe sus dependencias inyectadas y guarda una traza de cada respuesta en `logs/trazas.jsonl`.
- **`config.py`**: configuración (`.env`), la fábrica del LLM (`crear_llm`, `crear_llm_juez`), el acceso por defecto y `comprobar_envio`.
- **`servicio.py`**: comprobaciones comunes de la API y el MCP (longitud de la pregunta, colección, LLM, `comprobar_salida`) y el cerrojo que hace que las consultas vayan de una en una.
- **`api.py`**: API FastAPI. `/buscar`, `/preguntar` (con SSE del progreso) y `/salud`, con límite por IP, tope diario, timeout y cancelación si el cliente se desconecta.
- **`mcp_server.py`**: servidor MCP por stdio con `buscar_documentacion` y `preguntar`.
- **`web/`**: frontend en Angular, servido por nginx con CSP con nonce. En el build `demo`, el servicio de la API se cambia por un reproductor de respuestas grabadas.
- **`evaluate.py` y `juez.py`**: evaluación de la búsqueda (recall, MRR), de las respuestas y del filtro por permisos; juez de fidelidad y corrección.

## Flujo de una pregunta desde la web (modo grafo)

1. El navegador envía `POST /api/preguntar` a nginx, que lo reenvía a la API sin el prefijo `/api/`. Si la API no responde, nginx devuelve un 503 "arrancando" en JSON.
2. `api.py` aplica el límite por IP y el tope diario, y `servicio.comprobar_pregunta` valida la pregunta. La consulta espera su turno (`servicio.CERROJO`) y corre en un hilo, con el timeout de la petición.
3. `grafo.responder` recorre el grafo con el acceso fijo `config.ACCESO_POR_DEFECTO` (solo lo público):
   - `decidir` clasifica la pregunta; casi todas van a buscar.
   - `recuperar` llama a `retrieve.buscar` y, antes de que los fragmentos lleguen a ningún LLM, `config.comprobar_envio` falla en cerrado si alguno no es público y el proveedor es externo.
   - `evaluar` se queda con los fragmentos relevantes (puntuación del reranker o LLM juez). Si no hay ninguno, `reescribir` reformula la pregunta una vez y se vuelve a `recuperar`; si sigue sin haber, `sin_respuesta`.
   - `generar` construye el prompt y llama al LLM; `validar_salida` deja pasar solo una respuesta con citas válidas o "No lo tengo".
4. Al terminar cada nodo, la API manda un evento SSE con su nombre (sin contenido).
5. Antes de devolver nada, `servicio.comprobar_salida` vuelve a comprobar que todos los fragmentos son públicos. Después llega el evento con la respuesta, ya validada, y sus citas.
6. La web pinta la respuesta con las fuentes en notas al margen y la traza en cascada. Si el usuario cancela o se desconecta, la API corta el grafo en el siguiente nodo.

En modo directo, el paso 3 es `generate.responder` (búsqueda, `comprobar_envio`, LLM y validación), sin progreso por nodos. Desde el servidor MCP, el camino es el mismo a partir del paso 3, por stdio y sin nginx.
