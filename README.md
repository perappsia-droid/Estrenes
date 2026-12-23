# Estrenes
Estrenes setmanals

El dilluns a les 07:00 UTC, GitHub Actions obté el catàleg de TMDB i Movie of the Night. El pas de construcció consulta OMDb per identificador IMDb obtingut de TMDB. Els secrets TMDB_API_KEY, STREAMING_API_KEY i OMDB_API_KEY només s'utilitzen a Actions. Les puntuacions de TMDB i OMDb es reutilitzen durant sis dies de manera independent. Si un proveïdor falla, se'n conserven les últimes notes i se'n torna a provar l'actualització en la següent execució. El JSON indica si les puntuacions s'han actualitzat parcialment. Si falta un identificador TMDB en una alta del catàleg, es busca per IMDb (només s'accepta una coincidència inequívoca). Les pàgines ja rebudes es conserven si una altra falla; el límit de consultes no ha augmentat.

La mitjana sobre 10 combina les fonts disponibles amb el mateix pes. RT és el percentatge de crítiques positives. RT i Metacritic es divideixen per deu. Les notes automàtiques de sèries són globals. Cada correcció local té prioritat fins que es buida el camp. Les còpies anteriors continuen sent compatibles.

Les altes es dedupliquen per plataforma, identificador TMDB i temporada; el títol només serveix de recurs quan falta l'identificador. Els registres antics sense identificador que coincideixen amb una temporada es fusionen i les notes històriques es mantenen separades. La web prioritza el JSON de la mateixa publicació i, si falla, consulta el de GitHub. La interfície migra les dades locals i manté les notes manuals, fins i tot si canvia el títol del catàleg.

Proves locals sense claus, des de l'arrel del repositori: `python -m unittest discover -s scripts` i `node scripts/test_client.js`.



Les notes disponibles no es reemplacen per valors buits si el proveïdor deixa de retornar una puntuació; un canvi real d'identificador IMDb continua invalidant les notes de l'identificador anterior. OMDb reintenta una sola vegada errors transitoris de connexió o servidor, no els límits de quota. L'interruptor «Mostrar infantiles» fa reversible l'exclusió de títols i franquícies clarament infantils del llistat i del rànquing, sense esborrar puntuacions ni comentaris. No exclou tota l'animació ni el cinema familiar.
