# Estrenes
Estrenes setmanals

El dilluns a les 07:00 UTC, GitHub Actions obté el catàleg de TMDB i Movie of the Night. El pas de construcció consulta OMDb per identificador IMDb obtingut de TMDB. Els secrets TMDB_API_KEY, STREAMING_API_KEY i OMDB_API_KEY només s'utilitzen a Actions. Les puntuacions es reutilitzen durant sis dies i, si falla OMDb, es conserven les últimes disponibles per al mateix identificador.

La mitjana sobre 10 combina les fonts disponibles amb el mateix pes. RT és el percentatge de crítiques positives. RT i Metacritic es divideixen per deu. Les notes automàtiques de sèries són globals. Cada correcció local té prioritat fins que es buida el camp. Les còpies anteriors continuen sent compatibles.

Proves locals sense claus amb `python -m unittest discover -s scripts`.
