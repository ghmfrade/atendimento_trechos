Possuimos qiom trecho 2026.csv (dados de passageiros transportados informados)
colunas relevantes:
DATA_REF - mes do dado
NUM_AUTOS - INTEGER com o numero do Autos
NUM_DIGITO - conjunto do itinerario com numero da parcial (A - 1, ou A - 2)
NOME_LINHA - identificacao da linha
NOME_EMPRESA - nome da empresa
NOME_CARAC - caracteristica da linha
MUNICIPIO_SECAO_INI - nome do municipio inicio do trecho
MUNICIPIO_SECAO_FIM - nome do municipio fim do trecho
PASS_TRANSP_EFET_IDA;PASS_TRANSP_EFET_VOLTA;PASS_TRANSP_ESCOLAR_IDA_VOLTA;PASS_TRANSP_GRATIS_IDA_VOLTA;PASS_TRANSP_IDOSO_IDA_VOLTA (passageiros) - trabalhar com a soma deles (que é o total de passageiros transportados na ida e na volta)

trechos_autos_intermunicipais.csv (trechos atendidos pelos autos de linha)
CIDADE_INI;CIDADE_FIM;N_AUTOS;EMPRESA;DESCRICAO;CARACTERISTICA

OBS:
Um Autos é um número, ou seja, 0001A 0001B 0001C é tudo Autos 0001.

Considera-se um trecho desatendido por um Autos, aquele trecho que não tiver passageiros transportados. Sendo o par cidade_ini e cidade_fim, N_Autos.
Exemplo:
ADAMANTIDA X AMERICANA, AUTOS 7847A, não tem atendimento no qiom trecho 2026.csv (exemplo não sei se é verdade), filtrando o n_autos (7847), e o itinerario A (aglomera passageiros totais transportados os A-1 e A-2 em um A só, se der 0 o trecho está desatendido).

Vários trechos estão desatendidos, ou com 0 passageiros transportados ou sem registro algum de dado apresentado (sem o trecho no qiom)

Preciso de uma lista da seguinte forma:

EMPRESA X.
Autos de linha completamente desatendidos (todos os trechos desse Autos tem 0 passageiros transportados):

0001
trechos itinerario A:
H X B
B X Y
Y X W
trechos itinerario B (SE HOUVER):
A X B
B X C
C X D
A X D

0002
trechos
...

0005
...

Autos de linha parcialmente desatendidos:

AUTOS 7847
trechos desatendidos do itinerario A:
A X B
A X C
B X C
trechos desatendidos do itienrario B (SE HOUVER):
...
