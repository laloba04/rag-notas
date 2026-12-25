# Decisiones técnicas

Cada decisión con las alternativas que había, por qué se eligió y qué consecuencias tiene. El "Por qué" de las decisiones 1-40 es el texto de la tabla que estaba en el README, sin cambios.

## Recuperación

### 1. Embeddings `intfloat/multilingual-e5-large` en local

- **Alternativas:** Embeddings por API (p. ej. OpenAI), que sacarían los documentos de la red; o bge-m3 en local, que no necesita los prefijos query:/passage:.
- **Por qué:** Documentos en español; los datos no salen de la máquina
- **Consecuencias:** Los modelos se ejecutan en CPU y la primera ingesta tarda varios minutos (ver Limitaciones del README). Las consultas llevan el prefijo `query: ` y los fragmentos `passage: `, como pide el modelo.
- **Fuente:** `ingest.py`, `retrieve.py`; commit `963c854`

### 2. Troceado en dos fases: por cabeceras Markdown y después en fragmentos de 800 caracteres con 100 de solape

- **Alternativas:** Tamaño fijo por caracteres, recursivo sin tener en cuenta las cabeceras, o troceado semántico. El tamaño de 800 está pendiente de comparar con otros.
- **Por qué:** Cada fragmento pertenece a una sola sección. El tamaño es un punto de partida, pendiente de comparar con otros
- **Consecuencias:** Al cambiar el troceado no hay que rehacer el conjunto de evaluación, porque se evalúa por contenido (decisión 29).
- **Fuente:** `ingest.py` (`trocear`); commits `963c854` y `9288dc9`

### 3. Ruta de secciones al inicio de cada fragmento (p. ej. `Pods > Uso de Pods`)

- **Alternativas:** Fragmentos sin contexto, o "contextual retrieval" (un LLM escribe una frase de contexto por fragmento), más caro.
- **Por qué:** El fragmento conserva su contexto aunque se recupere suelto
- **Consecuencias:** Ninguna documentada.
- **Fuente:** `ingest.py`; commit `963c854`

### 4. Reranker cross-encoder `BAAI/bge-reranker-v2-m3` sobre 25 candidatos

- **Alternativas:** Solo la búsqueda vectorial: recall@1 0,57 frente a 0,65 con reranker, el mismo recall@5 (0,91).
- **Por qué:** +0,08 de recall@1 a cambio de ~8 s por consulta en CPU. Con GPU el coste bajaría mucho
- **Consecuencias:** Unos 8-10 s más por consulta en CPU; es la parte que más tarda de cada respuesta.
- **Fuente:** `retrieve.py`; commit `fdc76f6`

### 16. Búsqueda híbrida (BM25 + vectorial con Reciprocal Rank Fusion, k=60) antes del reranker, desactivada por defecto

- **Alternativas:** Combinar las puntuaciones en vez de los puestos (descartado: no son comparables). Dejarla activada (descartado: sin reranker baja el recall@5 de 0,91 a 0,83).
- **Por qué:** Implementada y medida, pero no mejora (ver [Resultados](../README.md#resultados)). RRF combina puestos, no puntuaciones, porque las de BM25 y las del coseno no son comparables; k=60 es el valor del artículo original. Se mantiene en el código para poder medirla con otros corpus
- **Consecuencias:** Código que no se usa por defecto (`HIBRIDA=false`), mantenido para medirla con otros corpus.
- **Fuente:** `retrieve.py`; commits `18b4f2f` y `5ecbf17`

### 17. Índice BM25 en memoria, construido con los mismos fragmentos de Chroma

- **Alternativas:** La búsqueda de texto completo de una base de datos (Postgres con `tsvector`) u OpenSearch, para producción.
- **Por qué:** Con 610 fragmentos, leerlos de Chroma y construir el índice tarda 0,08 s y no hay que mantener otro almacén. En producción usaría la búsqueda de texto completo de la base de datos (Postgres con `tsvector` y configuración en español) u OpenSearch, que se actualizan con cada documento y no ocupan memoria del proceso
- **Consecuencias:** Hay un índice por nivel de acceso, para que BM25 también respete el filtro por permisos (README, "Filtro por permisos").
- **Fuente:** `retrieve.py`; commits `18b4f2f` y `7d66b02`

### 29. Evaluación por contenido (`texto_esperado`), no por id de fragmento

- **Alternativas:** Evaluar por id de fragmento.
- **Por qué:** Se puede cambiar el troceado sin rehacer el conjunto de evaluación
- **Consecuencias:** El recall puede subestimar: un fragmento correcto que no contenga el `texto_esperado` cuenta como fallo (README, "Respuestas: pipeline directo frente al grafo").
- **Fuente:** `evaluate.py`, `eval/golden_set.json`; commits `53d15f4` y `8bc5727`

## Generación y grafo

### 5. LLM local `qwen2.5:14b` con Ollama, servido desde otro equipo de la red con GPU (RTX 4080)

- **Alternativas:** Groq por API, que se añadió después como opción (decisión 12). Los modelos `-cloud` de Ollama, descartados porque mandan los datos a sus servidores (decisión de configuración del 2026-10-08, al montar Ollama en `1baf94a`; no queda en el código).
- **Por qué:** Sin coste por consulta y los documentos no salen de la red local. El firewall solo admite conexiones del equipo de desarrollo, porque Ollama no tiene autenticación
- **Consecuencias:** Hace falta un equipo con GPU encendido para responder; si está apagado, `/salud` y el MCP lo dicen y la búsqueda sigue funcionando.
- **Fuente:** `generate.py`, `config.py`; commit `1baf94a`

### 6. Prompt que obliga a usar solo el contexto, con una frase fija para "no lo tengo" y citas `[n]`

- **Alternativas:** Un prompt sin salida explícita para "no lo sé" y sin citas obligatorias.
- **Por qué:** Permitir explícitamente el "no lo sé" reduce las invenciones; las citas hacen la respuesta auditable. Las citas a fragmentos inexistentes se detectan en post-proceso
- **Consecuencias:** Hay respuestas que dicen "No lo tengo" aunque la información esté en los fragmentos; la web distingue ese caso de una respuesta bloqueada por la validación (commit `a672b57`; prueba manual del 2026-11-22).
- **Fuente:** `generate.py` (`construir_prompt`); commits `1baf94a` y `c9221fb`

### 7. Capa agéntica y correctiva en un solo `StateGraph` de LangGraph

- **Alternativas:** Un bucle propio en Python, o cadenas de LangChain (LCEL) sin grafo, con las que las ramas y los bucles quedan menos claros. No se valoraron otros frameworks de agentes.
- **Por qué:** El flujo (decidir, evaluar, reintentar) queda explícito, se puede dibujar y se prueba nodo a nodo. Reutiliza la búsqueda y el prompt del pipeline directo, sin reimplementarlos
- **Consecuencias:** En este corpus el grafo no mejora al pipeline directo (ver Resultados del README).
- **Fuente:** `grafo.py`; commit `c8ae3ff`

### 8. `decidir` con salida estructurada en categorías; solo las sociales van a `directo`

- **Alternativas:** Un sí/no ("¿hay que buscar?"), que fue la primera versión y mandó una pregunta técnica a `responder_directo`.
- **Por qué:** Ante la duda, buscar: responder un dato técnico de memoria es peor que tardar unos segundos más. Si el LLM falla al clasificar, también se busca
- **Consecuencias:** Casi todas las preguntas pasan por la búsqueda, también las de la categoría "otra".
- **Fuente:** `grafo.py` (nodo `decidir`); commit `c8ae3ff`; README, "Primera versión del grafo"

### 9. Evaluación de relevancia configurable: puntuación del reranker con umbral 0,5 o LLM juez sí/no

- **Alternativas:** Las dos están implementadas. El LLM juez da el mismo recall@5 que el reranker (0,87) y, en la medición del 2026-10-24 (antes de las mitigaciones), dejaba pasar menos fragmentos (1,26 de media frente a 2,17) (README, "Respuestas: pipeline directo frente al grafo").
- **Por qué:** El reranker ya puntúa cada fragmento al buscar, así que filtrar no cuesta nada (0,00 s frente a 2,59 s del juez). 0,5 es la frontera de decisión de su salida (una probabilidad); no se calibra con 28 preguntas para no sobreajustar
- **Consecuencias:** Con 0,5, el grafo con reranker deja sin respuesta la pregunta del rebase, que el pipeline directo responde bien (README, Conclusiones).
- **Fuente:** `grafo.py` (nodo `evaluar`), `config.py`; commits `3533e86` y `c8ae3ff`

### 10. Máximo 1 reescritura

- **Alternativas:** Más de una reescritura.
- **Por qué:** Si una reformulación no encuentra nada relevante, lo más probable es que el corpus no tenga la respuesta; cada reintento cuesta ~10 s de búsqueda
- **Consecuencias:** En la evaluación, 7 de 28 preguntas pasan por `reescribir` con reranker y 6 de 28 con LLM juez (README, "Respuestas: pipeline directo frente al grafo"). La reescritura no arregla la pregunta del rebase (problema de vocabulario).
- **Fuente:** `grafo.py`, `config.py`; commit `c8ae3ff`

### 11. Límites: 10 pasos de grafo, timeout por paso y por llamada al LLM

- **Alternativas:** Sin límite de pasos ni timeouts.
- **Por qué:** El camino más largo posible son 7 pasos; el límite corta cualquier bucle por error. Si se supera un límite, la respuesta es "No lo tengo"
- **Consecuencias:** Un test lo comprueba: con 100 reintentos permitidos, el límite de pasos corta y responde "No lo tengo" (`tests/test_grafo.py`, `test_el_limite_de_pasos_corta_y_responde_no_lo_tengo`).
- **Fuente:** `config.py`, `grafo.py`; commits `3533e86` y `c8ae3ff`

### 12. Proveedor y modelo del LLM solo en `.env`, con una sola fábrica (`config.crear_llm()`) para Ollama y Groq

- **Alternativas:** Antes había dos caminos al LLM: el grafo por LangChain y el pipeline directo por HTTP a mano con `requests`, que solo servía para Ollama.
- **Por qué:** Cambiar de modelo o de proveedor no toca el código, y el pipeline directo y el grafo no pueden usar LLM distintos por error. Si falta el modelo o la clave, el programa falla con un mensaje claro. Ollama por defecto: los datos solo salen de la red si se elige así
- **Consecuencias:** Cada paquete de proveedor se importa dentro de la fábrica: quien usa Ollama no carga `langchain_groq` (`config.py`, `crear_llm`).
- **Fuente:** `config.py` (`crear_llm`); commits `3533e86`, `a265293` y `9177860`

### 14. Trazas en JSON por línea con ruta, reintentos, latencia por nodo y fragmentos antes/después de evaluar

- **Alternativas:** Guardar el texto de la pregunta.
- **Por qué:** Permite auditar cada respuesta. De la pregunta solo se guarda un hash y su longitud, no el texto
- **Consecuencias:** Sin el texto de la respuesta en la traza, a veces no se puede saber qué escribió exactamente el modelo (`grafo.py`, `guardar_traza`; prueba manual del 2026-11-22).
- **Fuente:** `grafo.py`; commits `3533e86` y `c8ae3ff`

### 15. Dependencias del grafo inyectadas (LLM y búsqueda)

- **Alternativas:** Tests contra Ollama y los modelos reales.
- **Por qué:** Los tests prueban el enrutado con funciones simuladas, sin Ollama ni modelos (245 tests de Python en ~5 s, contando los de RRF, permisos, prompt injection, la fábrica del LLM, el bloqueo hacia proveedores externos, las métricas, el juez, el servidor MCP, la API, los kernels desactivados y las condiciones de las excepciones de nginx; el frontend tiene 56 más, con Vitest, en ~4 s)
- **Consecuencias:** Los tests corren en el CI sin `.env`, sin `chroma/` y sin modelos.
- **Fuente:** `grafo.py`, `tests/test_grafo.py`; commits `c8ae3ff` y `f67b36c`

## Seguridad

### 18. Filtro por permisos en la búsqueda (`where` de Chroma sobre el metadato `confidencialidad`), por defecto solo `publico`

- **Alternativas:** Filtrarlo en el prompt (descartado: el LLM no es un control de acceso). Filtrar después de buscar: si se piden 5 y se quitan los restringidos, pueden quedar 2 (commit `7d66b02`).
- **Por qué:** Lo que no se recupera no puede llegar al LLM. Filtrarlo en el prompt ("no uses los documentos restringidos") dependería de que el modelo obedezca, y el LLM no es un control de acceso. Ver [Seguridad](../README.md#seguridad)
- **Consecuencias:** La evaluación de calidad se hace con acceso total y el filtro se mide aparte (`evaluate.py --permisos`). Quien llama declara su nivel: no hay autenticación (ver Limitaciones).
- **Fuente:** `retrieve.py`; commits `7d66b02`, `85948d4` y `26de57a`

### 13. Comprobación de cada fragmento antes de enviarlo a un proveedor externo

- **Alternativas:** Quitar en silencio los fragmentos restringidos y responder con el resto (descartado: daría una respuesta peor sin que nadie supiera por qué).
- **Por qué:** El filtro de la búsqueda depende del acceso de quien pregunta; esto depende de adónde van los datos. Con acceso total y Groq, lo restringido no sale, y se avisa con un error en vez de quitarlo en silencio
- **Consecuencias:** Con acceso total y un proveedor externo, la pregunta da `PermissionError`. La pregunta del usuario sí llega a Groq: esta comprobación protege los documentos, no lo que escribe el usuario (README, "Nada restringido hacia un proveedor externo").
- **Fuente:** `config.py` (`comprobar_envio`, `PROVEEDORES_LOCALES`); commit `35342dc`

### 19. Validación de salida por estructura (cita válida o "No lo tengo"), no por palabras prohibidas

- **Alternativas:** Buscar palabras prohibidas en la respuesta.
- **Por qué:** Buscar la palabra del ataque bajaría el contador de la prueba sin proteger de nada. En caso de duda, falla en cerrado
- **Consecuencias:** Una respuesta sin cita se bloquea aunque sea buena: le pasó 3 de 3 veces el 2026-11-23 a una pregunta de prueba de la portada; el día anterior respondió con cita (prueba manual del 2026-11-22 y el 2026-11-23). En la web se ve como "salida bloqueada".
- **Fuente:** `generate.py` (validación de salida); commit `c9221fb`

## Evaluación

### 20. Juez propio con salida estructurada (Pydantic), no Ragas

- **Alternativas:** Ragas.
- **Por qué:** Una sola llamada por respuesta devuelve fidelidad (afirmación a afirmación) y corrección. Ragas hace varias llamadas por respuesta, y con el límite de tokens por minuto del plan gratuito de Groq sería mucho más lento; además, el juez propio se puede leer y explicar entero
- **Consecuencias:** El juez propio se puede leer entero. Su corrección falla a veces en los dos sentidos (revisión manual: 7 de 10 de acuerdo).
- **Fuente:** `juez.py`; commit `c6c2a74`

### 21. Juez distinto del generador (Groq `gpt-oss-120b` frente a `qwen2.5:14b` local)

- **Alternativas:** Usar el mismo modelo que genera.
- **Por qué:** Un modelo que se juzga a sí mismo tiende a darse por bueno. Si el juez es el mismo, la evaluación lo avisa y lo apunta en el JSON (`juez_igual_a_generador`)
- **Consecuencias:** Para no evaluarse a sí mismo, el juez tiene que ser otro modelo (`LLM_JUEZ_*`); en la evaluación publicada es `gpt-oss-120b` en Groq, así que necesita su clave. El juez también pasa por `comprobar_envio`, porque la evaluación usa acceso total (`config.py`, `crear_llm_juez`; `juez.py`).
- **Fuente:** `config.py` (`crear_llm_juez`), `juez.py`; commits `35342dc` y `c6c2a74`

### 22. Un error del juez nunca es un veredicto

- **Alternativas:** Contar un error del juez como veredicto.
- **Por qué:** Ante un 429 o un error transitorio se reintenta (respetando `retry-after` o con espera exponencial). Si sigue fallando, la respuesta queda "sin juzgar", fuera de los porcentajes y contada aparte. Antes de calcular nada se comprueba que no hay veredictos vacíos o con error mezclados con los válidos
- **Consecuencias:** Una evaluación con errores no da porcentajes engañosos: las respuestas sin juzgar se cuentan aparte.
- **Fuente:** `juez.py`, `evaluate.py`; commit `c6c2a74`

## Servidor MCP

### 23. Servidor MCP con el SDK oficial de Python (`mcp` 2.3, clase `MCPServer`, que en la versión 1 se llamaba `FastMCP`) y transporte stdio

- **Alternativas:** Código propio para cada cliente. Un transporte por red, que abriría un puerto.
- **Por qué:** MCP es el protocolo estándar para dar herramientas a un asistente, así que sirve para cualquier cliente compatible sin código propio para cada uno. Stdio no abre ningún puerto: el servidor solo habla con el proceso que lo arranca
- **Consecuencias:** El asistente tiene que arrancar el servidor como proceso hijo en el mismo equipo.
- **Fuente:** `mcp_server.py`; commit `b9f3061`

### 24. Dos herramientas: una sin LLM (`buscar_documentacion`) y otra con el grafo (`preguntar`)

- **Alternativas:** Solo una herramienta con el grafo.
- **Por qué:** El asistente ya es un LLM: muchas veces le basta con leer los fragmentos y redactar él. La búsqueda funciona aunque el equipo de Ollama esté apagado
- **Consecuencias:** Con `buscar_documentacion`, el que redacta es el modelo del asistente, que corre fuera de nuestra red.
- **Fuente:** `mcp_server.py`; commit `b9f3061`

### 25. El MCP reutiliza `retrieve.buscar`, `grafo.responder`, `config.ACCESO_POR_DEFECTO`, `config.comprobar_envio` y el delimitador del prompt (sacado a `generate.documentos_delimitados` sin cambiar el prompt ya medido)

- **Alternativas:** Reimplementar los controles en el servidor MCP.
- **Por qué:** Una sola implementación de cada control: si mejora el delimitador o el bloqueo, mejora también para el MCP
- **Consecuencias:** Las comprobaciones comunes de la API y el MCP viven en `servicio.py`.
- **Fuente:** `mcp_server.py`, `generate.py`, `servicio.py`; commits `e04752d`, `b9f3061` y `27b3e5d`

### 26. Salida en texto con el delimitador y un aviso, no en JSON

- **Alternativas:** Devolver también una copia en JSON, como hacía la primera versión.
- **Por qué:** Lo que lee el modelo es el texto; el aviso y las etiquetas tienen que llegarle igual que al LLM del pipeline
- **Consecuencias:** Un cliente que quiera datos estructurados tiene que usar la API web.
- **Fuente:** `mcp_server.py`; commit `0bf1dfe`

### 27. `k` fuera de 1-10 se ajusta y se avisa en la salida, en vez de dar error

- **Alternativas:** Dar error con `k` fuera de rango.
- **Por qué:** Un modelo que pide `k=50` recibe algo útil y sabe qué ha pasado; el límite evita respuestas enormes que llenen el contexto del asistente
- **Consecuencias:** Ninguna documentada.
- **Fuente:** `mcp_server.py`; commit `b9f3061`

### 28. El docstring de cada herramienta dice qué cubre la documentación y qué no

- **Alternativas:** Descripciones genéricas, con las que el modelo usaría las herramientas para cualquier pregunta.
- **Por qué:** Es la descripción que ve el modelo para decidir cuándo usarla: si no dice que solo hay Kubernetes, Git y HTTP, la llamará para cualquier cosa
- **Consecuencias:** Ninguna documentada.
- **Fuente:** `mcp_server.py`; commit `b9f3061`

## API y frontend

### 30. SSE en vez de WebSocket para el progreso

- **Alternativas:** WebSocket.
- **Por qué:** La comunicación va en un solo sentido (del servidor al navegador) y es HTTP normal: pasa por nginx sin configuración especial
- **Consecuencias:** El frontend lee el SSE con `fetch` y `ReadableStream`, porque `EventSource` solo admite GET (`web/src/app/api.service.ts`).
- **Fuente:** `api.py`; commit `f358149`

### 41. El streaming es del progreso del grafo (nodo a nodo), no de los tokens de la respuesta

- **Alternativas:** Enviar los tokens según los genera el LLM.
- **Por qué:** "La respuesta solo se envía cuando ha pasado la validación de salida: mandar los tokens según se generan enseñaría una respuesta con prompt injection antes de poder bloquearla." (README, "Usarlo desde la web"). El SSE manda solo el nombre de cada nodo al terminarlo, sin contenido (`api.py`, `eventos`).
- **Consecuencias:** La respuesta aparece de golpe al final; mientras, la web enseña la traza en vivo.
- **Fuente:** `api.py`, `grafo.py` (`al_pasar`); commits `356d00c` y `f358149`

### 31. Un solo origen: nginx sirve el frontend y reenvía `/api/` a la API

- **Alternativas:** Frontend y API en orígenes distintos, con CORS.
- **Por qué:** Sin CORS que abrir, y la API no publica puertos
- **Consecuencias:** `/docs` de FastAPI no carga detrás de nginx (ver "Usarlo desde la web" en el README).
- **Fuente:** `web/nginx.conf`, `docker-compose.yml`; commit `a8d7a5d`

### 32. Proxy de confianza por IP fija (la de nginx), no por red

- **Alternativas:** Confiar en toda la red de Docker.
- **Por qué:** Desde el host se llega a la API por la puerta de enlace de la red de Docker: confiar en toda la red dejaría falsear `X-Forwarded-For` y saltarse el límite por IP
- **Consecuencias:** La IP de nginx en la red de compose es fija.
- **Fuente:** `api.py`, `config.py`, `docker-compose.yml`; commit `a8d7a5d`

### 34. 503 "arrancando" de nginx cuando la API no responde, y nombre de la API resuelto en cada petición

- **Alternativas:** Dejar el 502 en HTML de nginx, que era el comportamiento anterior.
- **Por qué:** Un 502 en HTML no dice nada y la web lo tomaba por "sin conexión". Con un error en el mismo formato que los de la API, la web sabe esperar y reintentar sola. Resolver en cada petición evita que nginx dependa del orden de arranque de los contenedores
- **Consecuencias:** nginx usa `resolver` y un `proxy_pass` con variable. Eso invalidó la condición de una excepción de Trivy sin que se viera (ver `docs/problemas.md`).
- **Fuente:** `web/nginx.conf`, `web/src/app/chat/`; commit `4685dd8`

### 35. CSP con nonce para los estilos de Angular

- **Alternativas:** `'unsafe-inline'` en `style-src`.
- **Por qué:** Sin `'unsafe-inline'`, que permitiría estilos inyectados; nginx genera un nonce distinto en cada petición
- **Consecuencias:** `index.html` va con `Cache-Control: no-store`, para que no se reutilice el nonce (`web/nginx.conf`, `location = /index.html`). En la demo grabada (GitHub Pages) no hay nonce: la CSP va en un `<meta>`.
- **Fuente:** `web/nginx.conf`, `web/cabeceras-seguridad.conf`; commit `a8d7a5d`

### 36. Markdown con un analizador propio y solo un subconjunto (negrita, código, listas), sin `innerHTML`

- **Alternativas:** Texto plano, como en la primera versión. Una librería de Markdown con un saneador de HTML.
- **Por qué:** Las respuestas del modelo usan bloques de código y negrita, y en texto plano se leían mal. Una librería de Markdown genera HTML que habría que sanear; el analizador propio devuelve datos y no sabe crear imágenes ni enlaces, así que no hay nada que sanear
- **Consecuencias:** Solo se ven párrafos, negrita, código y listas; nada de imágenes ni enlaces en las respuestas.
- **Fuente:** `web/src/app/markdown.ts`; commit `303aa7e`

### 37. Tailwind compilado en el build, no por CDN

- **Alternativas:** Tailwind por CDN. CSS propio, que era el de la primera versión del frontend (commit `3949760`: `chat.css` y `styles.css`).
- **Por qué:** Sale un `.css` estático del propio origen, así que la CSP no cambia. La versión por CDN mete un script externo y estilos en línea, que la CSP bloquearía
- **Consecuencias:** Ninguna documentada.
- **Fuente:** `web/`; commit `303aa7e`

### 38. Fuentes (IBM Plex) desde npm, servidas por nuestro nginx

- **Alternativas:** Google Fonts u otro CDN.
- **Por qué:** Sin peticiones a Google Fonts ni a otros servidores (`font-src 'self'`), y con la versión fijada en `package-lock.json` como cualquier dependencia
- **Consecuencias:** Ninguna documentada.
- **Fuente:** `web/package.json`; commit `303aa7e`

### 39. Las posiciones de las barras y las notas, por enlace de estilo de Angular (CSSOM)

- **Alternativas:** Atributos `style=""` en el HTML (los bloquea la CSP).
- **Por qué:** La CSP bloquea los atributos `style=""` del HTML, pero no los cambios de estilo desde JavaScript
- **Consecuencias:** Ninguna documentada.
- **Fuente:** `web/src/app/chat/`; commit `303aa7e`

### 43. Demo grabada en GitHub Pages en vez de despliegue en vivo

- **Alternativas:** Desplegar la API en un plan gratuito (ninguno sin tarjeta da ~4 GiB de RAM). Un modo recortado de la aplicación.
- **Por qué:** Ver la sección "Demo grabada" del README: no cabe en nada gratuito sin tarjeta, y las respuestas grabadas son reales y se dice que lo son.
- **Consecuencias:** La demo no admite preguntas libres y no se actualiza sola: hay que volver a grabarla con `scripts/grabar_demo.py`.
- **Fuente:** `scripts/grabar_demo.py`, `web/src/app/demo.ts`, `.github/workflows/pages.yml`; commits `8a919b3` y `ff25882`

## Docker y CI

### 33. Modelos en un volumen, no en la imagen

- **Alternativas:** Meter los modelos en la imagen.
- **Por qué:** Son 4,3 GB: en la imagen, cada construcción y cada subida los repetiría. A cambio, el primer arranque los descarga (~10 min medidos)
- **Consecuencias:** El primer arranque es lento (ver Limitaciones); hasta que acaba, nginx responde el 503 "arrancando".
- **Fuente:** `docker-compose.yml`, `docker/arrancar-api.sh`; commit `a8d7a5d`

### 40. El CI falla solo con vulnerabilidades que tienen arreglo

- **Alternativas:** Fallar con cualquier vulnerabilidad HIGH o CRITICAL, tenga arreglo o no.
- **Por qué:** Lo que no tiene arreglo no se resuelve actualizando: bloquear por ello dejaría el CI en rojo sin nada que hacer. Se ve en el informe y las excepciones caducan
- **Consecuencias:** Lo que no tiene arreglo sale en el informe del resumen de cada ejecución. Hacen falta excepciones, con caducidad, para lo que tiene arreglo pero no nos afecta (decisión 42).
- **Fuente:** `.github/workflows/ci.yml`; commits `556b0c6` y `8010d66`

### 42. Las excepciones de Trivy caducan y sus condiciones se comprueban solas

- **Alternativas:** Excepciones sin fecha, o con la condición solo escrita en un comentario (así estaban hasta el 2026-12-10).
- **Por qué:** Cada excepción lleva el motivo, la condición que la hace válida y una fecha de caducidad: al caducar, el CI vuelve a fallar y obliga a revisarla. Una condición escrita solo en un comentario dejó de cumplirse sin que nadie lo viera (ver `docs/problemas.md`); desde entonces `scripts/comprobar_nginx.py` falla si nginx usa alguna directiva que invalide una excepción.
- **Consecuencias:** Hay que revisar las excepciones cada vez que caducan. Las 6 de nginx 1.30.6 se quitaron el 2026-12-25, al pasar a nginx 1.30.9, y ahora no hay ninguna; la comprobación se queda para la próxima. Corre en los tests (sobre `web/nginx.conf`) y en el CI (sobre `nginx -T` de la imagen).
- **Fuente:** `.trivyignore.yaml`, `scripts/comprobar_nginx.py`, `tests/test_comprobar_nginx.py`; commits `556b0c6` y `69c54d3`
