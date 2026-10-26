"""v3.0.1: "esta classificação tem filhas?" numa passada só.

Antes cada conta era comparada com todas as outras (any(c.startswith(x + '.') for c in classes)): com 2.400 contas
são 5,7 milhões de comparações a cada abertura do Radar/Demonstrativos (~4 s). Aqui cada classificação marca os
seus ancestrais uma vez; 'tem filhas' passa a ser uma consulta a um conjunto. Mesmo resultado."""


def com_filhas(classes, nivel_max=None) -> set:
    """Classificações que têm alguma descendente em `classes` (só descendentes até `nivel_max`, se informado)."""
    pais = set()
    for c in classes:
        partes = str(c).split('.')
        if nivel_max is not None and len(partes) > nivel_max:
            continue
        for i in range(1, len(partes)):
            pais.add('.'.join(partes[:i]))
    return pais
