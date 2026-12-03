CREATE TABLE orders (
	id VARCHAR NOT NULL, 
	customer_id VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE products (
	sku VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	price NUMERIC(12, 2) NOT NULL, 
	on_hand INTEGER NOT NULL, 
	PRIMARY KEY (sku)
);

CREATE TABLE order_lines (
	order_id VARCHAR NOT NULL, 
	sku VARCHAR NOT NULL, 
	quantity INTEGER NOT NULL, 
	unit_price NUMERIC(12, 2) NOT NULL, 
	PRIMARY KEY (order_id, sku), 
	FOREIGN KEY(order_id) REFERENCES orders (id), 
	FOREIGN KEY(sku) REFERENCES products (sku)
);

CREATE TABLE payment_events (
	payment_id VARCHAR NOT NULL, 
	order_id VARCHAR NOT NULL, 
	type VARCHAR NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	received_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (payment_id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
);

CREATE TABLE refunds (
	id SERIAL NOT NULL, 
	order_id VARCHAR NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	reason VARCHAR NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
);

CREATE TABLE reservations (
	order_id VARCHAR NOT NULL, 
	sku VARCHAR NOT NULL, 
	quantity INTEGER NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (order_id, sku), 
	FOREIGN KEY(order_id) REFERENCES orders (id), 
	FOREIGN KEY(sku) REFERENCES products (sku)
);

