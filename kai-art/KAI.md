# Kai, la mascota de kAIros: fitxa de personatge

Fitxa per a qui hagi de redibuixar o animar en Kai (persones o IA). Els fitxers SVG d'aquesta carpeta són la referència visual. Aquest text explica què no pot canviar.

## Qui és
En Kai és un cavall antropomòrfic amb túnica grega i corona de llorer. La seva gràcia és el **floc** de cabells del front, molt exagerat. Ve del mite de **Kairos**, el déu grec del moment oportú: quan passava, l'havies d'agafar pel floc. A l'app, cada dia que el pacient fa el registre "agafa el floc". Si un dia no pot, no passa res: Kairos torna a passar cada dia. En Kai mai renya ni castiga.

## Fitxers
| Fitxer | Què és |
| --- | --- |
| `kai_full_de_vistes.svg/.png` | Full de vistes: de front, 3/4, perfil i d'esquena, a la mateixa escala i sobre la mateixa línia de terra |
| `kai_front.svg/.png` | De front, saludant (la pose principal) |
| `kai_3-4.svg/.png` | 3/4, girat cap a la dreta de l'espectador |
| `kai_perfil.svg/.png` | Perfil, mirant a la dreta |
| `kai_esquena.svg/.png` | D'esquena: crinera pel clatell, cinta del llorer i cua |
| `kai_estats_animic.svg/.png` | Els 3 estats d'ànim (semàfor) |

Tots els SVG són vectors plans, sense degradats ni textures, i amb un llenç de 400 × 520 per vista.

## Proporcions (en unitats del llenç de 400 × 520)
- Alçada total: ~480, de la punta del floc a les peülles. El cap amb les orelles fa ~40 % de l'alçada (estil "chibi").
- Cap: rectangle arrodonit de ~128 d'ample, més alt que ample. El musell és una el·lipse clara que ocupa el terç inferior.
- Ulls: grans, rodons, blancs i amb contorn fosc. La pupil·la té una lluentor blanca a dalt a la dreta.
- Orelles: triangles punxeguts amb l'interior rosat.
- Túnica (quitó): trapezi que s'eixampla cap avall, amb una vora taronja a baix i una banda taronja en diagonal d'una espatlla al maluc contrari.
- Braços i cames: tubs marrons amb "mans" i peülles el·líptiques fosques.
- Floc: forma de flama o ploma que surt del front cap amunt i a la dreta, amb 3 puntes i una línia de llum.

## Paleta
| Part | Hex |
| --- | --- |
| Pelatge | `#9A6440` (contorn `#7A4A2D`) |
| Crinera, floc, peülles, pupil·les | `#2E1D15` (llum `#5A3B2B`) |
| Musell | `#D9AE8A` |
| Ratlla blanca del front | `#F3E3D3` |
| Interior de les orelles | `#E9B8A0` |
| Galtes | `#E59A7E` al 60 % |
| Llorer | `#5E9E4F` (branca `#3F7A35`) |
| Túnica | `#FBF4E6` (contorn `#D9CBB0`, plecs `#E8DCC4`) |
| Banda i vora de la túnica | `#F07D00` |

L'app fa servir els colors de l'Hospital del Mar: blau `#006699`, blau fosc `#004A70`, blau clar `#E7F0F9` i taronja d'accent `#F26A0F`. En Kai hi encaixa sense canvis.

## Estats d'ànim (el semàfor)
L'estat d'ànim es llegeix pel floc:
| Estat | Floc | Cara i pose | Color de fons |
| --- | --- | --- | --- |
| Bon dia (verd) | Al vent, cap amunt, amb ratlles de vent | Ulls oberts, somriure, saluda | `#DDF3E4` |
| Dia regular (groc) | Caigut de costat | Parpelles mig closes, boca recta, braços avall | `#FCEFD2` |
| Dia dur (vermell) | Sobre els ulls | Cella trista, boca cap avall, tassa calenta a les mans, "z z" | `#F6E1E4` |

## Regles
- Sempre el floc exagerat, el llorer i la túnica amb la banda taronja.
- Sempre amable: no s'enfada ni renya, i a l'estat vermell només descansa.
- Estil pla, formes simples i contorns suaus. Res de realisme, 3D o degradats forts.
- Text de les ratxes: "Has agafat el floc N dies" (o "Has cogido el mechón N días" a la versió en castellà de l'app). Si es trenca la ratxa no hi ha càstig, i la constància es premia amb el llorer daurat.
- En Kai no és un metge i no dona consells mèdics.
