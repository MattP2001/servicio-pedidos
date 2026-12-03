# Servicio de pedidos

Servicio backend que gestiona los pedidos de una plataforma de e-commerce: alta del pedido con
reserva de stock, confirmación del pago por webhook, despacho, entrega, cancelación y
reembolsos.

## Cómo correrlo

Necesita Docker.

```bash
docker compose up --build          # API en http://localhost:8000, docs en /docs
docker compose run --rm app pytest # tests de dominio y de punta a punta contra Postgres
```

## Endpoints

| Método | Ruta | Qué hace |
|---|---|---|
| `POST` | `/products` | Alta de un producto con su stock |
| `GET` | `/products/{sku}` | Stock físico y disponible (descontando reservas) |
| `POST` | `/orders` | Crea el pedido y reserva el stock |
| `GET` | `/orders/{id}` | Estado, líneas y reembolsos |
| `POST` | `/orders/{id}/ship` · `/deliver` | Avanza el pedido en su ciclo de vida |
| `POST` | `/orders/{id}/cancel` | Cancela; si estaba pagado, genera el reembolso total |
| `POST` | `/orders/{id}/refunds` | Reembolso parcial |
| `POST` | `/webhooks/payments` | Notificación del proveedor de pagos |

## Diseño

- **El dominio no conoce la base de datos.** `app/domain/` modela el pedido, el inventario y
  los pagos con reglas puras y testeables sin Postgres. `app/service.py` abre la transacción,
  carga, aplica la regla y guarda.
- **Las reglas de negocio están juntas** en `app/policies.py`: cuánto dura una reserva, desde
  qué estados se puede cancelar, en cuáles se acepta un reembolso parcial. Cambiar una regla del
  negocio es cambiar un valor, no buscarlo por el código.
- **Ciclo de vida del pedido:** `pending → paid → shipped → delivered`, con `cancelled` como
  salida desde los estados que permite la política. Una transición inválida es un `409`.
- **Stock:** al crear el pedido se reserva; la reserva vence si no llega el pago y se confirma
  (sale del stock físico) cuando llega. Las filas de producto se bloquean (`SELECT … FOR
  UPDATE`) para que dos pedidos simultáneos no reserven la misma unidad.
- **Webhook idempotente:** asumo que el proveedor puede reenviar el mismo evento (a confirmar). La clave primaria por
  `event_id` en `payment_events` hace que un reenvío no vuelva a marcar el pedido como pagado,
  incluso si dos entregas llegan a la vez.
- **Esquema en `db/schema.sql`:** el DDL de PostgreSQL, generado desde las tablas de
  `app/db.py` con `docker compose run --rm app python -m app.ddl > db/schema.sql`.
- **Montos en `Decimal`** y `NUMERIC(12,2)`, nunca en `float`.

## Preguntas al Product Owner

_Pendiente: se completa con lo que se aclaró en la conversación._

## Uso de IA

Usé un asistente de IA durante todo el desarrollo, y esto es lo que hizo y lo que no:

- **Le delegué** el andamiaje (FastAPI, SQLAlchemy, docker compose), el primer borrador de los
  endpoints y de los tests de punta a punta, y la redacción de este README.
- **Decidí y revisé a mano** el modelo de estados, dónde viven las reglas de negocio, la
  estrategia de idempotencia del webhook y el bloqueo de stock. La primera propuesta del
  asistente resolvía la idempotencia solo en memoria, lo que no aguanta dos réplicas del
  servicio; la cambié por la restricción en la base.
- **Verifiqué** que cada test fallara antes de escribir el código que lo hace pasar.

## Pendiente

- Verificar la firma del proveedor de pagos en el webhook antes de confiar en el cuerpo.
- Un proceso periódico que libere las reservas vencidas; hoy se liberan cuando entra otro
  pedido de los mismos productos.
- Migraciones con Alembic en lugar de `create_all`.
