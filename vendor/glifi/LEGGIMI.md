# Glifi della base 3D

Sono Montserrat Medium e Montserrat Bold in formato glyph PBF (SDF), per le etichette di MapLibre: un file per ogni blocco di 256 caratteri, e solo per i blocchi che contengono almeno un carattere. Vengono dal font della pagina, `vendor/fonts/montserrat-latin.woff2` (variabile, licenza OFL in `vendor/fonts/OFL.txt`). Come sono stati fatti:

1. istanze statiche a peso 500 e 700, con fontTools (`fontTools.varLib.instancer`);
2. file PBF con fontnik 0.7.7 (`fontnik.range` da 0 a 65535, a passi di 256), togliendo poi i file vuoti.

Il build li copia in `dist/3d/glifi/`.
