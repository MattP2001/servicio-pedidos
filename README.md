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
| `POST` | `/jobs/expire-reservations` | Expira los pedidos sin pagar cuya reserva venció (para un scheduler) |

## Diseño

- **El dominio no conoce la base de datos.** `app/domain/` modela el pedido, el inventario y
  los pagos con reglas puras y testeables sin Postgres. `app/service.py` abre la transacción,
  carga, aplica la regla y guarda.
- **Las reglas de negocio están juntas** en `app/policies.py`: cuánto dura una reserva, desde
  qué estados se puede cancelar, en cuáles se acepta un reembolso parcial. Cambiar una regla del
  negocio es cambiar un valor, no buscarlo por el código.
- **Ciclo de vida del pedido:** `pending → paid → shipped → delivered`. `pending → expired` si
  vence la reserva sin pago, y `cancelled` como salida desde los estados que permite la política.
  Una transición inválida es un `409`.
- **Stock:** al crear el pedido se reserva por 15 minutos; si no llega el pago, el pedido pasa a
  `expired` y el stock vuelve al disponible. Lo hace `POST /jobs/expire-reservations`, y también
  cada pedido nuevo antes de reservar. Cuando llega el pago, la reserva se confirma (sale del
  stock físico). Las filas de producto se bloquean (`SELECT … FOR UPDATE`) para que dos pedidos
  simultáneos no reserven la misma unidad.
- **Webhook idempotente por `payment_id`:** el proveedor entrega *at-least-once*, así que el
  mismo pago puede llegar varias veces. La clave primaria por `payment_id` en `payment_events`
  hace que un reenvío no vuelva a marcar el pedido como pagado, incluso si dos entregas llegan a
  la vez.
- **Esquema en `db/schema.sql`:** el DDL de PostgreSQL, generado desde las tablas de
  `app/db.py` con `docker compose run --rm app python -m app.ddl > db/schema.sql`.
- **Montos en `Decimal`** y `NUMERIC(12,2)`, nunca en `float`.

## Preguntas al Product Owner

Lo que aclaré con Laura (PO de Checkout) antes de diseñar, y lo que quedó como supuesto:

| Pregunta | Respuesta | En el código |
|---|---|---|
| ¿Se compra solo con cliente registrado o también como invitado? | No está definido; lo práctico | `customer_id` es un texto libre: sirve para los dos casos |
| ¿Preferencia de framework o de modelo de datos? | Queda a mi criterio | FastAPI, SQLAlchemy Core y PostgreSQL |
| ¿Cuánto dura la reserva de stock y qué pasa si no se paga? | **15 minutos** desde que se crea el pedido; vencida, el stock vuelve y el pedido queda expirado | `RESERVATION_TTL`, estado `expired` y el job de expiración |
| ¿El proveedor puede mandar el mismo webhook más de una vez? | Sí, *at-least-once*: idempotente por `payment_id` | Clave primaria por `payment_id` |

**Supuestos sin confirmar:**

- **Cancelación y reembolsos.** No lo pregunté: asumí que se cancela en `pending` o `paid`
  (con reembolso total si estaba pagado) y que hay reembolsos parciales desde `paid`. Está todo
  en `app/policies.py` para cambiarlo cuando se confirme.
- **Pago que llega después de vencer la reserva.** Hoy responde `409` y el pedido sigue
  expirado. Habría que acordar con el PO si se reembolsa automáticamente o se intenta revivir el
  pedido si todavía hay stock.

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
- Programar `POST /jobs/expire-reservations` en un scheduler (cada minuto) y protegerlo para
  que solo lo llame el scheduler.
- Migraciones con Alembic en lugar de `create_all`.
