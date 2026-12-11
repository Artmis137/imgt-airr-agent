# Notes IMGT et AIRR pour l'agent

## Origine des données
IMGT/V-QUEST et IMGT/HighV-QUEST peuvent exporter leurs résultats au format AIRR (fichier tabulé .tsv, une ligne par séquence ou réarrangement). Les noms de colonnes suivent le standard AIRR Rearrangement (v_call, j_call, junction_aa, productive, etc.).

## Nomenclature des gènes IMGT
Un nom comme IGHV1-69*01 se lit ainsi : IGH = locus des chaînes lourdes d'immunoglobuline, V = gène variable, 1 = sous-groupe (famille), 69 = numéro du gène, *01 = allèle. Les loci courants sont IGH, IGK, IGL pour les immunoglobulines et TRA, TRB, TRG, TRD pour les récepteurs T. Quand l'assignation est ambiguë, plusieurs allèles ou gènes peuvent apparaître dans le même champ, séparés par des virgules. Pour compter un gène sans tenir compte de l'allèle, on filtre sur le préfixe (v_call LIKE 'IGHV1-69*%'). Pour une famille, on filtre sur 'IGHV1-%'.

## Séquence productive
Dans IMGT, un réarrangement est dit productif s'il ne contient pas de codon stop et si la jonction V-J est en phase (in-frame). Dans le format AIRR, la colonne productive est un booléen (T/F dans le fichier, TRUE/FALSE dans la base). Les colonnes stop_codon et vj_in_frame détaillent les deux critères.

## Jonction et CDR3
Selon IMGT, la jonction (junction) va de la cystéine 2nd-CYS 104 jusqu'au tryptophane ou à la phénylalanine J-TRP/PHE 118 inclus. Le CDR3-IMGT correspond aux positions 105 à 117 : la jonction est donc le CDR3 plus un acide aminé de chaque côté. junction_aa et cdr3_aa sont les traductions en acides aminés. junction_length est une longueur en nucléotides. Pour la longueur du CDR3 en acides aminés, utiliser LENGTH(cdr3_aa).

## Abondance et clonotypes
duplicate_count indique le nombre de lectures identiques regroupées sous une même séquence : une analyse pondérée par l'abondance utilise SUM(duplicate_count), une analyse par séquence unique utilise COUNT(*). Un clonotype est souvent défini comme le même gène V, le même gène J et le même CDR3 en acides aminés ; cette définition varie selon les études et doit être précisée dans la réponse.

## Identité au germinal
v_identity est le pourcentage d'identité entre la région V de la séquence et le gène germinal le plus proche. Une identité plus faible indique davantage de mutations somatiques (hypermutation), surtout pour les lymphocytes B mémoires ou plasmocytes.
