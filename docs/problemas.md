# Problemas resueltos durante el desarrollo

Problemas encontrados al construir rag-notas, cómo se resolvieron y dónde está la fuente. Van por orden cronológico.

## Búsqueda, generación y grafo

### `decidir` mandaba preguntas técnicas a la respuesta directa

- **Problema:** en la primera versión del grafo, el nodo `decidir` era un sí/no ("¿hay que buscar?") y mandó una pregunta técnica ("¿Cómo rehago la última confirmación…?") a `responder_directo`, sin buscar.
- **Solución:** el LLM clasifica en categorías explícitas con una lista cerrada, y solo las sociales van a `directo`. Ante la duda, o si el LLM falla al clasificar, se busca. Se detectó con el mismo conjunto de evaluación con el que después se midió, y así lo dicen las limitaciones.
- **Fuente:** `grafo.py` (nodo `decidir`); commit `c8ae3ff`; README, "Primera versión del grafo".

### Un ejemplo del conjunto de evaluación en el prompt de reescribir

- **Problema:** el prompt de `reescribir` tenía un ejemplo sacado de una respuesta del conjunto de evaluación ("reorganizar" = rebase), lo que le daba la respuesta de la pregunta 4: sobreajuste.
- **Solución:** se quitó el ejemplo y se volvió a medir todo. Sin él, la pregunta 4 sigue fallando (es un problema de vocabulario de la traducción).
- **Fuente:** README, "Primera versión del grafo"; resultados de esa versión en `eval/resultados/` (2026-10-24, 13:10-13:25); `grafo.py`.

### La traza apuntaba mal el método de evaluación y `decidir` medía 0 s

- **Problema:** la traza guardaba el método de evaluación de `.env`, no el que usaba el grafo. Y `decidir` medía 0 s porque la llamada al LLM estaba en la arista condicional, no en el nodo.
- **Solución:** la traza guarda el método real (con un test), y la llamada pasó al nodo; la arista solo lee la decisión.
- **Fuente:** `tests/test_grafo.py` (`test_la_traza_no_guarda_el_texto_de_la_pregunta` comprueba que la traza guarda el método real), commit `f67b36c`; lo de `decidir`, prueba manual del 2026-10-24.

### El formato de cita del prompt de las mitigaciones

- **Problema:** la primera versión del prompt con mitigaciones de prompt injection hablaba del "atributo n" de cada documento, y el modelo citaba `[n]`, `[n1]` o `[n=1]`. La validación lo bloqueaba y los "No lo tengo" en las 23 preguntas con respuesta subieron de 1 a 6 en el pipeline directo.
- **Solución:** se corrigió el formato de cita una sola vez. Con esa versión: 1/23, 2/23 y 2/23 "No lo tengo" y 0 respuestas bloqueadas en las 28 preguntas. Como el fallo se vio en el mismo conjunto que se usa para medir, está en las limitaciones.
- **Fuente:** `generate.py`; commits `c9221fb` y `5f32332`; `eval/resultados/2026-11-07_1756` a `_1811`; README, "Coste en respuestas normales".

### `qwen3` en Groq fallaba con la salida estructurada

- **Problema:** el grafo usa salida estructurada (`Decision` y `Juicio`). Con `qwen/qwen3.8-27b`, Groq rechazaba parte de las llamadas (error 400): el modelo se inventaba el nombre de la herramienta que debía rellenar. En `decidir` el fallo no se habría visto, porque ante un error el grafo busca igualmente; en `juzgar` lo rompería.
- **Solución:** se eligió `openai/gpt-oss-120b`, con el que se comprobó a mano que la salida estructurada funciona, sin tocar el código.
- **Fuente:** README, "LLM local o por API"; commit `5c21345`.

## Evaluación

### La revisión manual del juez tenía una entrada mal marcada

- **Problema:** en la revisión manual de 10 veredictos del juez se publicó un acuerdo de 8 de 10. La entrada de la pregunta 8 estaba marcada como acuerdo por error.
- **Solución:** se corrigió la marca y el resultado definitivo es 7 de 10 (70 %). El README dice que se publicó 8 de 10 y por qué cambió.
- **Fuente:** `eval/revision/`; commits `5b097d2` y `a16f324`.

## Servidor MCP

### Las herramientas MCP devolvían el resultado dos veces

- **Problema:** las herramientas devolvían el texto y además una copia en JSON.
- **Solución:** solo texto, con el delimitador y el aviso, que es lo que lee el modelo.
- **Fuente:** `mcp_server.py`; commit `0bf1dfe`.

## API y frontend

### "No lo tengo" detectado en cualquier parte de la respuesta

- **Problema:** probando la interfaz, la API marcaba `no_lo_tengo` si la frase aparecía en cualquier parte de la respuesta, y la web tiraba el texto y afirmaba que el corpus no cubría la pregunta, cosa que no sabe. Además, con "No lo tengo" devolvía como "citas" fragmentos que la respuesta no citaba.
- **Solución:** `no_lo_tengo` solo si la respuesta es exactamente la frase. La web enseña lo que dijo el modelo y distingue "no lo ha encontrado en los fragmentos" de "la validación descartó la respuesta" (campo `salida_bloqueada`). Las citas son solo los fragmentos citados con `[n]`.
- **Fuente:** `api.py`, `web/src/app/chat/`; commits `f358149` y `a672b57`.

### Consultas que seguían después de que el cliente se fuera

- **Problema:** si el cliente cortaba el SSE, el grafo seguía hasta el final con el turno cogido, y una consulta cortada no dejaba traza.
- **Solución:** al desconectarse se activa una señal y el grafo se corta en el siguiente nodo; una consulta que aún esperaba turno no llega a ejecutarse. La traza guarda los nodos que llegaron a terminar.
- **Fuente:** `tests/test_api.py` (`test_si_el_cliente_cierra_el_sse_el_grafo_para_en_el_siguiente_nodo`, `test_una_consulta_cancelada_mientras_espera_turno_no_se_ejecuta`, `test_sin_streaming_tambien_se_cancela_si_el_cliente_se_va`), `tests/test_grafo.py` (`test_si_algo_corta_el_recorrido_queda_en_la_traza`); commits `356d00c` y `f358149`.

### `/salud` esperaba en la cola y decía "modelos cargados" antes de tiempo

- **Problema:** `/salud` esperaba al cerrojo de las consultas, y `modelos_cargados` pasaba a `true` en mitad del calentamiento.
- **Solución:** `/salud` no usa el cerrojo y responde aunque haya una consulta en curso. `modelos_cargados` solo pasa a `true` tras una búsqueda de calentamiento completa.
- **Fuente:** `tests/test_api.py` (`test_salud_responde_aunque_haya_una_consulta_en_curso`), `servicio.py` (`cargar_modelos`), `api.py`; commit `f358149`.

### Dos `/salud` a la vez al arrancar daban 500

- **Problema:** si al arrancar llegaban dos peticiones a la vez (se vio al coincidir una petición con el healthcheck), `/salud` podía dar 500; después se recuperaba solo. Cada `/salud` creaba su propio `PersistentClient`, y Chroma 1.5.9 apunta la ruta como abierta antes de terminar de abrirla: el segundo hilo usaba un cliente a medias (`'RustBindingsAPI' object has no attribute 'bindings'`) y, al fallar, lo quitaba de la lista compartida, con lo que también podía fallar el primero (`KeyError: './chroma'`). Con dos peticiones lanzadas a la vez en contenedores de solo lectura recién arrancados, las dos daban 500 en 6 de 6 arranques.
- **Solución:** `retrieve.cliente_chroma()` abre Chroma una sola vez por proceso, con un cerrojo propio, y lo usan `/salud` y la búsqueda. No es el cerrojo de las consultas, así que `/salud` sigue sin hacer cola. Con el arreglo, 200 en las dos peticiones en 6 de 6 arranques, y sin concurrencia `/salud` responde lo mismo que antes, también sin colección (503) y con la base de datos dañada (500). Los tests alargan 0,2 s la apertura de Chroma para que los dos hilos coincidan siempre; sin el arreglo fallan.
- **Fuente:** `retrieve.py` (`cliente_chroma`), `servicio.py` (`contar_fragmentos`), `tests/test_api.py` (`test_dos_salud_a_la_vez_al_arrancar_responden_las_dos`, `test_salud_mientras_la_busqueda_abre_la_coleccion`); prueba manual en Docker del 2026-12-25.

## Docker

### El límite por IP se documentó como "la décima" y era la 11.ª

- **Problema:** el README de la fase de Docker decía que la petición que pasaba del límite era "la décima". La prueba se había hecho con una pregunta anterior todavía dentro del minuto.
- **Solución:** se repitió con la ventana vacía: con `LIMITE_POR_MINUTO=10` se admiten 10 y la 11.ª da 429. El texto se corrigió.
- **Fuente:** commits `73a00ea` (texto con "la décima") y `72f726b` (corregido); README, "Usarlo desde la web" y "Ejecutarlo con Docker".

### `docker stats` subestimaba la RAM de la API

- **Problema:** las primeras medidas de RAM salieron de `docker stats`. Los pesos de los modelos se mapean desde los ficheros, y el kernel le cuenta esas páginas al contenedor que las cargó primero: tras reiniciar daba 1,05 GiB con el proceso en 3,60 GiB residentes.
- **Solución:** la RAM se mide como memoria residente del proceso, y el README explica por qué `docker stats` no sirve para la API.
- **Fuente:** commits `73a00ea` y `72f726b`; README, "Medidas".

### Docker instalado como snap y `no-new-privileges`

- **Problema:** con Docker Engine instalado como snap (Ubuntu), ningún contenedor con `no-new-privileges` ejecuta nada ("exec ...: operation not permitted"), y a veces no deja parar contenedores.
- **Solución:** es un problema del entorno, no del proyecto. `docker-compose.yml` mantiene la opción, y para probar con el snap se usa un fichero de compose local que la quita. Con Docker Desktop funciona.
- **Fuente:** commit `73a00ea`; README, "Limitaciones".

### Imágenes con vulnerabilidades HIGH y CRITICAL con arreglo

- **Problema:** al añadir Trivy, las imágenes tenían vulnerabilidades HIGH y CRITICAL con arreglo.
- **Solución:** base Debian 13 (trixie) en vez de bookworm, dependencias actualizadas, parches del sistema al construir (`apt-get upgrade` / `apk upgrade`) y `USER` explícito. El CI falla solo con lo que tiene arreglo, y las excepciones caducan.
- **Fuente:** `Dockerfile`, `web/Dockerfile`, `requirements.txt`; commit `8010d66`.

### 502 en el primer arranque y nginx que no arrancaba sin la API

- **Problema:** mientras la API indexaba y descargaba modelos (unos 7 min la primera vez), nginx devolvía un 502 en HTML y la web decía que no podía conectar. Al probarlo salió un segundo fallo: con el contenedor de la API parado, nginx ni arrancaba (`host not found in upstream`), porque resuelve los nombres de `proxy_pass` al cargar la configuración.
- **Solución:** nginx responde un 503 "arrancando" en JSON con el formato de los errores de la API, y la web enseña un aviso y vuelve a comprobar cada 10 s. El nombre de la API va en una variable con `resolver`, así que se resuelve en cada petición y nginx arranca aunque la API no exista.
- **Fuente:** `web/nginx.conf`, `web/src/app/`; commit `4685dd8`.

## CI

### Falsos positivos de Gitleaks, uno de ellos en su propio fichero de excepciones

- **Problema:** después de subir la demo grabada, Gitleaks falló por un falso positivo en un test (la regla `generic-api-key` vio la palabra "secrets" del nombre de un documento seguida de otra cadena). El comentario que se añadió a `.gitleaksignore` para explicarlo repetía la misma pareja de cadenas y provocó un segundo fallo.
- **Solución:** cada falso positivo se excluye por su huella exacta (commit, fichero, regla y línea), y el comentario se reescribió sin repetir las cadenas. Como Gitleaks en modo `git` solo analiza commits, una prueba sobre el directorio de trabajo no vale: se comprueba sobre un commit (prueba manual del 2026-11-23, al corregirlo en `595d2a6`).
- **Fuente:** `.gitleaksignore`; commits `45e3709` y `595d2a6`.

### Una condición de las excepciones de Trivy dejó de cumplirse sin que nadie lo viera

- **Problema:** el 2026-12-02 caducaron las 6 excepciones de nginx 1.30.6 y el CI falló. Al revisarlas, la condición de CVE-2026-123634 ("mientras `proxy_pass` apunte a un nombre fijo") ya no se cumplía desde el commit `4685dd8`, que añadió `resolver` y un `proxy_pass` con variable. Nadie lo revisó porque la condición solo estaba escrita en un comentario. Se concluyó también que la imagen `nginx-unprivileged` con nginx 1.30.7 seguía sin publicarse, y no era verdad (ver el problema siguiente).
- **Solución:** la vulnerabilidad sigue sin aplicar, porque además necesita subpeticiones y esta configuración no crea ninguna. Se reescribió la condición y se amplió la caducidad hasta el 2026-12-24, con el plan de pasar a la imagen oficial de nginx 1.30.9 si para entonces no hay imagen. `scripts/comprobar_nginx.py` falla si nginx usa alguna directiva que invalide una excepción, en los tests (sobre `web/nginx.conf`) y en el CI (sobre `nginx -T` de la imagen). Control negativo: con `ssi on;` fallan los dos.
- **Fuente:** `.trivyignore.yaml`, `scripts/comprobar_nginx.py`, `tests/test_comprobar_nginx.py`, `.github/workflows/ci.yml`; commit `69c54d3`.

### La imagen de nginx que "no existía" se había mudado de cuenta

- **Problema:** la revisión del 2026-12-10 concluyó que la imagen sin root de nginx 1.30.7 no estaba publicada, y se amplió la caducidad de las 6 excepciones. Se había buscado en `nginxinc/nginx-unprivileged`, la cuenta antigua de Docker Hub. Desde la 1.30.6, la rama estable se publica en `nginx/nginx-unprivileged`, y allí la 1.30.7 estaba desde el 2026-11-18.
- **Solución:** `web/Dockerfile` usa `nginx/nginx-unprivileged:1.30.9-alpine`, fijada por digest, y se quitaron las 6 excepciones. La 1.30.9 se publicó el 2026-12-09 (más de dos semanas); el digest fijado es de la reconstrucción del 2026-12-21 de esa misma versión. Comprobado: sigue con uid 101, en el 8080 y con el pid en `/tmp`, y Trivy no encuentra vulnerabilidades HIGH ni CRITICAL en la imagen web. Lección: cuando una imagen "no se actualiza", leer el README de su repositorio antes de dar por hecho que no existe.
- **Fuente:** `web/Dockerfile`, `.trivyignore.yaml`; README de `nginx/docker-nginx-unprivileged` (sección "Image Registries") y su run 48351673175, que publicó la 1.30.9.

### El fallo de una imagen en Trivy tapaba el de la otra

- **Problema:** el 2026-12-24 caducaban las excepciones de nginx y el CI falló, pero no por nginx: falló la imagen de la API, por CVE-2026-150312 (pypdf 6.21.4) y CVE-2026-145808 (transformers 5.17.0). El bucle de Trivy paraba en la primera imagen que fallaba, así que la web ni se analizó. En local, la web también fallaba, por las 6 de nginx.
- **Solución:** el paso analiza todas las imágenes, apunta las que fallan y falla al final. pypdf sube a 7.2.0 y transformers a 5.25.0. Esa versión de transformers pide `huggingface-hub` 2.4 o superior, y sentence-transformers 6.1.0 y tokenizers 0.23.2 no admitían la 2.x: suben también, a 6.2.0 y 0.23.3. La evaluación de recuperación da los mismos puestos en las 23 preguntas, y Trivy no encuentra nada HIGH ni CRITICAL con arreglo en ninguna de las dos imágenes.
- **Fuente:** `.github/workflows/ci.yml`, `requirements.txt`, `eval/resultados/2026-12-25_1603` a `_1610`; run 51659427964.

### La ejecución semanal del CI falló por un error interno de GitHub

- **Problema:** el lunes 2026-12-07, la ejecución programada terminó en `startup_failure` en 2 s, sin crear ningún trabajo. La anotación del run era un error interno de GitHub, y ese día GitHub abrió un incidente de Actions. El correo de aviso llegó, pero GitHub no relanza la ejecución: esa semana no hubo análisis de vulnerabilidades.
- **Solución:** un segundo cron en el mismo workflow, los jueves a las 14:43 UTC, a una hora poco redonda porque los programados se retrasan a las horas en punto. Comprobado: las dos ejecuciones siguientes salieron en verde, el run 48735060665 (jueves, empezó el 2026-12-11 a las 07:17 UTC, unas 16,5 h tarde) y el 49439064115 (lunes 2026-12-15).
- **Fuente:** `.github/workflows/ci.yml`; commit `d95fc0e`; runs 47899647766, 48735060665 y 49439064115.
