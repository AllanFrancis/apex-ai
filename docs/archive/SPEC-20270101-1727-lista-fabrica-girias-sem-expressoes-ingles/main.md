# SPEC-20270101-1727-lista-fabrica-girias-sem-expressoes-ingles: Lista de fabrica das girias sem expressoes em ingles

**Porte:** P | **Áreas:** ia | **Branch:** spec/personalidade-engenheiro-prompt-ia-dicionario-gi | **Base:** main

## Pedido

> as falas que tem escritas em ingles nao fica com sutaque de ingles, vamos remover eles agora adicionar outra expressão.

## Contrato

- [x] muda ia/dicionario-de-fabrica: `audio.engineer_slang` em `config/settings.default.yaml` traz 24 expressões, todas em português (`language` "pt" e `meaning` vazio), porque a voz sintetizada lê inglês com sotaque de português; no lugar das quatro em inglês que a lista tinha entram "Que volta!" (era "Mega lap!"), "Acelera, acelera!" (era "Push, push!"), "Mete o pé!" (era "Send it!") e "Vamo que vamo!" (era "Let's go!"), cada uma com o mesmo "quando usar", estilo, intensidade, emoção e aviso ligado da que substitui; cada expressão tem `text`, `when`, `style` ("parceiro" ou "resenha"), `enabled`, `intensity` ("baixa", "media" ou "alta"), `emotion`, `language` ("pt" ou "en"), `meaning`, `example` (todas as 24 têm) e `alert`; seis vêm ligadas a um aviso: "Tá voando!", "Voltaça!" e "Que volta!" a `best_lap`, "Senta a bota!" a `rival_ahead_pit`, "Segura a onda." e "Carro limpo agora." a `incident_warning`; `settings.yaml` sem a chave usa a lista de fábrica, expressão gravada só com os quatro campos antigos ganha os padrões dos novos ("media", sem emoção, "pt", vazios) e linha inválida escrita à mão é descartada sem derrubar as outras (suposto)

## Memória

- ia decisão fabrica-so-em-portugues: as quatro expressões em inglês saíram da lista de fábrica porque Piper e Edge em pt-BR as leem com sotaque de português (ouvido pelo usuário); o idioma "en" e a regra do prompt sobre inglês ficam, para quem cadastrar uma por conta própria
- ia armadilha settings-do-usuario-guarda-a-lista-antiga: quem já gravou o dicionário pelas Configurações tem a lista inteira no `settings.yaml` e não recebe a troca; só o "Restaurar padrão" da seção de voz traz a lista nova

## Fora

- o idioma "Inglês" continua disponível na tela para quem quiser cadastrar uma expressão em inglês por conta própria
- pronúncia de inglês na voz sintetizada

## Fechamento

2027-01-01 17:31 · branch spec/personalidade-engenheiro-prompt-ia-dicionario-gi · base 8e97e2985c

- Contrato: 1 de 1 com prova
- Suíte completa: 2653 testes em 162,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: ia (~dicionario-de-fabrica, decisão fabrica-so-em-portugues, armadilha settings-do-usuario-guarda-a-lista-antiga)
- Decidido sem o usuário: ia/dicionario-de-fabrica
