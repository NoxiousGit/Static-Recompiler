# Validation — 29 novembre 2026

## Windows

REA MCP with Ghidra 12.2 opened the existing synthetic fixture SHA-256 `a361b968c44c6366a4866d3d7dff011ad870ce78d18d9ee2dbfd814b4cba6a64`; analysis of `_fixture_entry` produced retained evidence `ev_9a4bbb4b6aeb3fcf85588a068c13d0f4115be4b3fec11c0a84338c9da91a9c54`. Decompiled pseudocode is analysis output. This check does not demonstrate runtime behavior.

Three freshly assembled synthetic variants were exported by Ghidra to raw P-code, lowered to LLVM IR, and cross-compiled with NDK r29 into Android ELF AArch64. Unicorn 2.1.4 ARM1176 generated 3,172 test states per variant, visiting 20 instructions and 21 edges. Windows x64 LLVM output was compared to the oracle for each variant with ordinary and indexed return dispatch: six comparisons of 3,172 complete states passed. This verifies the tested fixtures only. The generated ELF was inspected as AArch64; no device execution is implied.

The unresolved BR24 control is rejected before output IR. The synthetic BR24 resolution changes `ebfffff7` to `eb000003` at site `0x1c`, target `0x30`. The resolved variant passed the same differential tests. This does not establish other relocation types, external imports or dynamic linking.

## Galaxy S23+

No new device test: ADB server startup failed in this environment. Prior historical device observations concern earlier builds and are not a test of this repository. No gameplay audit, game build or APK installation was performed.

## SHA-256 des entrées et sorties synthétiques

| Fichier | SHA-256 |
| --- | --- |
| `fixture.s` | `a610ba42836053bde3bb9b5a4a22bee4336a9650b79ae9ebd4bc796b558f9eb8` |
| `ExportFixturePcode.java` | `b7f68868111bc74c2329c6283fcd6b1ea0f919a4d103747302470565374def2a` |
| A : `fixture.macho` | `a361b968c44c6366a4866d3d7dff011ad870ce78d18d9ee2dbfd814b4cba6a64` |
| A : `fixture.ll` | `22dc137f310a98ad2088a4624e89292f488e04b8e7ce47c5ea928084847975c8` |
| A : ELF ARM64 | `9d50680591d078bbbe17b1a7bd58b9187592c186dfcad396c16c9a39ba2faf9d` |
| B : `fixture.macho` | `a7e7bacdd74c7da164ceb78d1166af28bc8249e838b24f6aabf497f9a194fc48` |
| B : `fixture.ll` | `7e957f8f8509cb813e99c4569919934d1787c789fb947d99c2cefc05d093f924` |
| B : ELF ARM64 | `17b68b1057a54298bfd40b03a02588188b2e2b7e593b67e41a79d89576a8c734` |
| BR24 : objet non résolu | `b30af0b95848e269ed23e9e88cc2bae5d624e00474d7f215daa90c6567312c14` |
| BR24 : objet résolu | `4ff4ac8f62aa00175cf4e983b60eabbceafae999dd2e8dd107a2bec7eaa36276` |

BR24 a produit le même IR et le même ELF ARM64 que A dans cet essai. Ces fichiers sont des sorties locales ignorées par Git ; les empreintes ne promettent pas la reproductibilité binaire pour d'autres versions d'outils.

## Composants extraits — reprise

La liste libre a été testée sous Windows : fusion de deux voisins, réutilisation partielle et exacte, liste vide, rejet d'un dépassement et réduction du sommet. Le helper Android a été compilé contre `android-34/android.jar` ; son fonctionnement sur appareil n'a pas été vérifié dans cette reprise. Le runtime complet et le launcher du jeu ne sont pas présents ; aucun code MPL n'est inclus. Les validations différentielles historiques n'ont pas été rejouées.

## Clonage et compilation indépendante — reprise

Un clone Git local a été effectué depuis le commit de revue, puis la fixture A a été assemblée, exportée par Ghidra, abaissée en LLVM IR et compilée en ELF Android AArch64 avec `Build-Fixture.ps1 -SkipOracle`, sans chemins vers les sources privées et sans Unicorn. Le test C de liste libre réussit dans ce clone ; le helper Java compile avec `android-34/android.jar`. Python compile également les scripts du banc. Aucun test différentiel ni test Galaxy n'a été relancé. Ghidra 12.2, NDK r29, Android SDK et JDK sont des prérequis externes explicitement fournis.
