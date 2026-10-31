# Instrucciones para quien escribe las preguntas

Vas a escribir las preguntas del benchmark. Tu trabajo decide si el resultado vale algo, así que lee esto entero antes de empezar.

## Qué puedes ver y qué no

- **Sí:** `corpus/notes.jsonl` (las 3.000 notas, una por línea en JSON: `id`, `source`, `path`, `title`, `content`), `corpus/SOURCES.md` y este fichero.
- **No:** ni Omoikane ni engram (su código, su documentación, sus README), ni `run.py`, ni `RESULTS.md`, ni `results/`. Tampoco ejecutes el benchmark. Si sabes cómo busca cada sistema, sin querer escribirás preguntas que le favorecen.
- No hables del contenido de las preguntas con quien mantiene Omoikane hasta que estén entregadas.

## Qué escribir

250 preguntas, en inglés, en cuatro tipos:

| Tipo | Cuántas | Qué es |
|---|---|---|
| `short` | 50 | 2-5 palabras clave, como se teclean en un buscador: `cargo yank undo`, `fzf preview window`. |
| `natural` | 80 | Una pregunta completa, como se la haría un desarrollador a su agente. Puede usar palabras de la nota. |
| `paraphrase` | 80 | La misma idea dicha con otras palabras. Evita el título y los términos propios de la nota: describe lo que hace la cosa en vez de nombrarla. Como regla, no más de una palabra de contenido (nombre, verbo o adjetivo con significado) en común con la nota, sin contar el nombre del proyecto. |
| `none` | 40 | Preguntas plausibles cuya respuesta **no** está en ninguna nota. La mitad sobre los mismos proyectos del corpus (algo que su documentación no cuenta aquí), la otra mitad sobre temas técnicos vecinos que no aparecen. |

## Cómo elegir las notas

- Reparte por fuentes: que salgan los 15 proyectos, más o menos en proporción a cuántas notas tiene cada uno en `notes.jsonl`.
- No escojas solo las notas fáciles o llamativas. Una forma honrada: ordena los ids, coge uno de cada N y escribe sobre esa nota salvo que de verdad no se pueda preguntar nada concreto de ella (entonces pasa a la siguiente y apúntalo).
- Pregunta también por detalles del medio y del final de la nota, no solo por lo que dice el título.
- Cada pregunta con respuesta tiene que tener **una sola nota que la responde mejor**. Antes de darla por buena, busca en `notes.jsonl` (con `grep` o similar) las palabras clave de la respuesta: si otra nota la responde igual de bien, cambia el detalle que preguntas o elige otra nota.
- Para las `none`, busca igual en el corpus y asegúrate de que nada la responde.
- Como mucho dos preguntas sobre la misma nota, y nunca dos del mismo tipo.

## Formato

Un fichero TSV por tanda en esta carpeta, por ejemplo `questions/blind-1.tsv`, en UTF-8. Una pregunta por línea, tres campos separados por tabulador:

```
tipo<TAB>id de la nota (o - en las none)<TAB>pregunta
```

```
short	cargo-405faf291e	cargo virtual workspace
natural	poetry-4b0dcd3b7b	How do I declare a separate group of dependencies for tests in Poetry?
paraphrase	tokio-16738441ae	Can the async runtime interrupt a job that hogs its worker thread?
none	-	What is the default port of a PostgreSQL server?
```

Las líneas que empiezan por `#` son comentarios: pon arriba quién las escribió (persona o agente y modelo) y la fecha. No uses tabuladores dentro de la pregunta.

`questions/smoke.tsv` no cuenta: son 10 preguntas de prueba de quien montó el arnés. No las copies ni te fijes en ellas.

## Comprobar y entregar

1. `python run.py --check --questions questions/blind-1.tsv` revisa el formato y que cada id exista. No ejecuta nada más.
2. Haz un commit solo con el fichero de preguntas **antes** de que nadie ejecute el benchmark con ellas. El resultado guarda el commit y la huella del fichero, así se ve que no se tocaron después.
3. Una vez entregadas no se cambian. Si aparece un error claro (un id equivocado, una `none` que sí tiene respuesta), se corrige en un commit aparte que diga qué cambia y por qué, y se publica junto a los resultados.

Si alguna vez hay que ajustar Omoikane o engram, se hará con una tanda nueva escrita igual, a ciegas; las tandas ya usadas para decidir algo se marcan en el comentario de cabecera.
