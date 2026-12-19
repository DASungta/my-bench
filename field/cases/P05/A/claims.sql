CREATE TABLE claims (
  tenant TEXT NOT NULL, request TEXT NOT NULL, delivery TEXT NOT NULL,
  UNIQUE (tenant, delivery)
);
