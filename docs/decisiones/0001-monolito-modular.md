# 0001 — El back sigue siendo un monolito modular

**Estado:** aceptada (28/11/2026). **Quién decide:** Cristhian, con la recomendación del asesor. Se puede cambiar con otra decisión numerada que reemplace a esta.

## Contexto
Se pidió una pasada de verificación de la arquitectura del back y una opinión sobre pasar a microservicios. Lo que hay hoy:
- Un equipo de 2 personas.
- Una sola base de datos (PostgreSQL + PostGIS) y un solo dominio: el censo arbóreo del campus.
- Una API pública de solo lectura y un panel de administración, los dos en el mismo proyecto Django.
- Poca carga: el mapa y la cartilla de un campus, sin picos que un solo servicio no aguante.

El problema real no era el tamaño del sistema sino que **nada hacía cumplir las capas**: la estructura existía en `docs/ARQUITECTURA.md`, pero dependía de que cada persona la respetara de memoria, y `apps/censo` había crecido por parches.

## Decisión
El back sigue siendo **un solo desplegable (monolito), ordenado en módulos con fronteras que se verifican solas**:
- Capas dentro de cada app: `admin`, `api` y comandos → `servicios` → `selectores` → `models`. Nadie importa hacia arriba.
- `apps.core` (lo técnico y compartido) no conoce al dominio; las constantes no importan de las apps.
- Las reglas son contratos de `import-linter` en `pyproject.toml` y corren en el CI (job `lint`) y en pytest (`tests/arquitectura/`). Un cruce de capas rompe el build.
- Ningún archivo del producto pasa de 300 líneas; lo verifica un test.

## Por qué no microservicios ahora
Partir en servicios cuesta, y hoy no paga nada a cambio:
- **Más piezas que operar:** un despliegue, una red, un registro y un monitoreo por servicio, para un equipo de 2.
- **Consistencia distribuida:** hoy un árbol, su sector, su especie y su historial se guardan en una sola transacción. Entre servicios, eso pasa a ser mensajes, reintentos y datos que pueden quedar a medias.
- **Versiones entre servicios:** cada cambio de un campo obligaría a coordinar contratos internos además del contrato público.
- **PostGIS es compartido por naturaleza:** «¿este árbol cae dentro de su sector?» es una consulta espacial entre dos tablas. Separarlas en bases distintas la vuelve una llamada de red.
- **No resuelve el problema que había.** El desorden era de fronteras internas, y eso se arregla con módulos verificados, no con procesos separados.

## Qué tendría que pasar para extraer un servicio
Cualquiera de estas señales, medida y no supuesta:
1. **Una parte necesita escalar distinto:** por ejemplo, la lectura pública recibe mucha más carga que el panel y una réplica de lectura o un caché ya no alcanzan.
2. **Una parte necesita otro ciclo de despliegue:** otro equipo la mantiene, o cambia tan seguido que desplegarla junto con el resto frena a los demás.
3. **Un trabajo pesado y aislable:** procesar fotos, generar reportes grandes o cálculos largos que no deben competir con la API. El primer paso ahí es una cola de tareas dentro del mismo proyecto, no un servicio nuevo.
4. **Una frontera de seguridad o de datos:** una parte maneja datos que no deben convivir con el resto.
5. **Un segundo dominio de verdad:** otro producto que reusa parte del censo y no debe arrastrarlo entero.

## Cómo se extraería, llegado el caso
Las capas de hoy son las costuras de mañana:
- La API pública ya solo lee por `selectores`; podría salir como servicio de lectura sobre una réplica sin tocar la escritura.
- La ingesta (planilla, cargas, calidad del registro) ya vive en `servicios` y no sabe de HTTP; podría moverse detrás de una cola.
- El contrato `contrato/openapi.yaml` no cambiaría para el front: es la frontera pública.

Antes de extraer algo: los contratos de capas en verde, los tests de casos de uso en verde y una medición que muestre el problema.

## Consecuencias
- Un solo despliegue, una sola base y transacciones simples.
- Las fronteras internas dejan de depender de la memoria de cada persona.
- Un módulo nuevo se ubica primero en `docs/ARQUITECTURA.md`; si hace falta una capa nueva, se suma al contrato en el mismo cambio.
