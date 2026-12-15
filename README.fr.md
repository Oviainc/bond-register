# Bond Register : Cautionnement Tenu

![Bond Register](docs/banner.svg)

Un registre de portefeuille de cautionnements, de capacité et
de renouvellements pour les entrepreneurs et les courtiers en
cautionnement (idée nº 50 du programme d'idées de revenus
OVIA). La capacité de cautionnement d'un entrepreneur décide
du volume de travail que l'entreprise peut soumissionner, et
pourtant les cautionnements en vigueur, la capacité déjà
engagée, les limites par projet et les limites globales, les
échéances et les mainlevées encore dues se trouvent
habituellement à trois endroits à la fois : le portail de la
caution, la feuille de calcul du courtier et un classeur,
rapprochés seulement au moment où une soumission est déjà sur
la table. Le registre conserve chaque cautionnement dans un
dossier vivant unique, de l'émission à la mainlevée, et
produit les deux artefacts dont le travail a besoin : un
**registre daté** par entrepreneur (capacité engagée et
libre, cautionnements en vigueur par créancier, renouvellements
en compte à rebours, mainlevées en cours, primes vérifiées) et
un **projet de liste de relance des mainlevées**, une entrée
par cautionnement qui retient de la capacité, prêt pour une
seule approbation humaine.

Bibliothèque standard Python uniquement. Local seulement :
des fichiers en entrée, des fichiers en sortie, rien n'est
envoyé nulle part et aucun système de caution n'est appelé.

## Ce que le registre calcule

| Résultat | Règle |
|---|---|
| Capacité engagée | Somme des montants pénaux des cautionnements au statut `live`, rien d'autre |
| Capacité libre | Limite globale moins la capacité engagée, déclarée seulement lorsque la configuration des limites couvre l'entrepreneur |
| Dépassement de la limite par projet | Un cautionnement en vigueur dont le montant pénal dépasse la limite par projet, signalé avec son excédent |
| Dépassement de la limite globale | Total engagé au-dessus de la limite globale, signalé avec son excédent ; être exactement à une limite, c'est être à l'intérieur |
| Compte à rebours des renouvellements | Un cautionnement en vigueur avec une date d'échéance, classé par bandes de 90, 30 et 7 jours, bande la plus serrée seulement |
| Candidat à la mainlevée | Un cautionnement en vigueur dont le projet porte une date d'achèvement, ou dont la date d'échéance est passée ; la capacité retenue est le montant pénal |
| Étape de relance | Comptée à partir de la date d'ancrage : étape 1, première demande (moins de 30 jours), étape 2, dossier de preuves (30 à 89), étape 3, escalade (90 à 179), étape 4, en retard prolongé (180 et plus) |
| Prime signalée | Une prime facturée sur un cautionnement à un statut fermé (mainlevée obtenue, expiré, annulé, jamais émis) |
| Prime vérifiée | Une prime facturée sur un cautionnement en vigueur |

La discipline des statuts est documentée dans
`bond_register/model.py` : seul le statut `live` engage de la
capacité. Un statut hors de la liste documentée n'est jamais
deviné : le cautionnement est tenu à l'écart de tous les
totaux et le registre le nomme comme non reconnu, de sorte
qu'une faute de frappe dans la source ne peut pas devenir
silencieusement de la capacité ou une prime. Un cautionnement
est candidat à la mainlevée au plus une fois (la date
d'achèvement ancre la relance lorsqu'elle est présente, sinon
l'échéance passée), de sorte que la capacité retenue n'est
jamais comptée deux fois. Les montants laissés vides dans
l'entrée restent inconnus : le cautionnement est enregistré et
compté, exclu des totaux en dollars, et le nombre de
cautionnements au montant inconnu est imprimé pour que
l'écart reste visible. Les dollars de primes et les dollars
de capacité sont des quantités différentes et sont totalisés
séparément partout.

## Format d'entrée

CSV de cautionnements avec une ligne d'en-tête. Colonnes
requises :

```
bond_id, contractor, project, obligee, amount, premium_billed,
rate, issue_date, expiry_date, completion_basis, status,
completion_date
```

- `bond_id` : le numéro propre du cautionnement, tel qu'écrit
- `contractor` : l'entreprise à laquelle le cautionnement
  appartient ; les lignes sont regroupées par ce champ, de
  sorte qu'un seul fichier peut porter tout le portefeuille
  d'un courtier
- `project`, `obligee` : tels qu'écrits dans la source
- `amount` : montant pénal, la capacité que le cautionnement
  engage pendant qu'il est en vigueur
- `premium_billed` : prime facturée pour la période courante
- `rate` : taux de prime tel qu'écrit ; conservé comme texte,
  jamais utilisé pour recalculer une prime
- `issue_date`, `expiry_date`, `completion_date` :
  AAAA-MM-JJ ; vide lorsque la source n'en a pas (un
  cautionnement jamais émis n'a pas de date d'émission ; un
  cautionnement à base d'achèvement n'a pas de date
  d'échéance)
- `completion_basis` : `date` ou `completion`
- `status` : `live`, `released`, `expired`, `cancelled` ou
  `never_issued`

Configuration des limites, en CSV ou en JSON, une entrée par
entrepreneur :

```
contractor, single_limit, aggregate_limit
```

La forme JSON accepte une liste d'objets portant ces clés, un
objet avec une liste `limits`, ou un objet associant chaque
nom d'entrepreneur à ses deux limites. Un entrepreneur sans
entrée est déclaré avec sa capacité engagée affichée et sa
capacité libre inconnue.

## Exécution

```
python -m bond_register samples/bonds-sample.csv --limits samples/limits-sample.csv --out out --today 2026-12-13
python -m unittest discover -s tests -v
```

`--today` fixe la date à partir de laquelle les comptes à
rebours et les étapes de relance sont mesurés (par défaut :
la date réelle du jour). `--limits` peut être omis, auquel
cas la capacité libre est inconnue pour chaque entrepreneur.
Pour chaque entrepreneur, l'exécution écrit
`register-<contractor>-<date>.md`,
`register-<contractor>-<date>.json` et
`chase-<contractor>-<date>.md` dans le répertoire de sortie,
et imprime une ligne de résumé par entrepreneur.

Le portefeuille d'exemple est fictif d'un bout à l'autre :
trois entrepreneurs, quatorze cautionnements, construits pour
exercer chaque règle (un portefeuille au-dessus de ses
limites, un portefeuille propre avec un jeune candidat à la
mainlevée, et un entrepreneur sans limites au dossier).

## Limites honnêtes

- Entrée CSV seulement. Cette version ne comporte aucun
  connecteur vers les portails des cautions, aucun flux de
  système de courtier et aucune lecture automatique des
  conditions des cautionnements : le portefeuille arrive
  comme un export ou une feuille de calcul enregistrée en
  CSV, et les limites arrivent comme configuration.
- Le registre lit le portefeuille qui lui est donné. Un
  cautionnement absent de l'export est absent du registre ;
  un statut erroné dans la source se propage, sauf qu'un
  statut non reconnu est tenu à l'écart et nommé plutôt que
  deviné.
- La liste de relance est un projet. Une personne approuve
  chaque dossier avant que quoi que ce soit parte, et la
  caution seule souscrit, continue et accorde la mainlevée :
  le registre assemble les preuves et compte les jours, et
  ne prend aucune décision lui-même.
- La revérification des primes prouve une seule chose : si
  le cautionnement contre lequel une prime a été facturée
  est en vigueur au registre. La correspondance entre le
  montant facturé et le taux et la durée du cautionnement
  est une lecture distincte que le registre n'effectue pas ;
  le taux est conservé tel qu'écrit et jamais recalculé.
- Les dates sont prises au pied de la lettre. Une date
  d'achèvement dans l'entrée est traitée comme l'achèvement
  du projet ; le registre ne vérifie pas les preuves
  d'achèvement, il assemble la relance autour de la date
  donnée.
- Un fichier, une exécution, une date de registre. La mise à
  jour continue, les ensembles de limites par caution et les
  connecteurs de portails sont des couches ultérieures,
  nommées ici pour que la frontière de cette version soit
  claire.
