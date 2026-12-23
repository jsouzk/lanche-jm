# Lanche J.M

Aplicação web para pedidos de lanchonete, com frontend em React/Vite e backend em Django REST Framework.

## Funcionalidades

- Cardápio por categoria com busca.
- Escolha de sabores para pizzas e combos.
- Carrinho com observação por item.
- Cotação oficial e cálculo de subtotal, entrega, taxa de cartão e troco pelo Django.
- Finalização pelo WhatsApp.
- Backend com API para cardápio, loja, áreas de entrega e pedidos.
- Admin do Django para gerenciar produtos, taxas e pedidos.

## Tecnologias

- React
- Vite
- Django
- Django REST Framework
- SQLite em desenvolvimento

## Como rodar o frontend

```bash
npm install
npm run dev
```

Por padrão, o frontend tenta usar a API em:

```bash
http://127.0.0.1:8000/api
```

Para trocar a URL, crie um arquivo `.env` na raiz:

```bash
VITE_API_URL=http://127.0.0.1:8000/api
```

## Como rodar o backend

```bash
cd backend
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_store --store-fixture staging
python manage.py createsuperuser
python manage.py runserver
```

O comando de carga usa o fixture de staging por padrÃ£o. A opÃ§Ã£o `--store-fixture production` existe somente para uma cÃ³pia local privada de `backend/orders/fixtures/store.json`; esse arquivo nÃ£o deve ser publicado.

Endpoints principais:

- `GET /api/health/`
- `GET /api/menu/`
- `GET /api/store/`
- `GET /api/orders/`
- `POST /api/orders/`
- `GET /api/orders/<codigo>/`

Admin:

```bash
http://127.0.0.1:8000/admin/
```

## Fluxo de pedido

O React envia os itens e as opções do pedido ao Django para obter uma cotação oficial. A cotação não cria nem salva um pedido. O backend consulta os preços e as taxas cadastradas e calcula os valores; o frontend não é a fonte desses valores.

Ao confirmar, o Django recalcula os valores e grava o pedido. O pedido só é considerado registrado depois que o frontend recebe a confirmação da API. O WhatsApp abre após essa gravação e a mensagem usa os dados e valores retornados pelo Django.

Se a API não confirmar a criação, o frontend não apresenta o pedido como registrado nem abre o WhatsApp. Quando a resposta do servidor é incerta, uma nova tentativa reutiliza a chave de idempotência para evitar duplicação. Se o pedido já foi gravado, mas o navegador não conseguiu abrir o WhatsApp, o cliente pode tentar abrir a conversa novamente sem criar outro pedido.

## Deploy atual

Frontend: https://lanchejm.vercel.app

## Autor

Julio Souza
