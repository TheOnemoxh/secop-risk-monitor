# 0005. Natural persons are masked at export, decided by document type and name

**Status:** accepted (2026-12-17), revised (2026-12-23)

## Context

Most SECOP II contracts go to individuals. Their contracts are public records,
but a dashboard that ranks "risky" contracts must not name private people. The
supplier's document type is often wrong or vague (`Otro`, `No Definido`), and
consortia are registered with document types other than NIT.

## Decision

A supplier is a natural person when the document is a cédula de ciudadanía;
when it is a NIT whose shape is not a company NIT (`8…` or `9…`, nine digits);
or, for any other type, unless the name is clearly an organisation (S.A.S.,
consorcio, unión temporal, fundación, municipio, …). Unclear cases are masked.

People appear as `Persona natural` with a masked document, their name and
document are removed from contract descriptions, and they never enter the
supplier rankings. The person/company flag is not a model feature.

The committed test sample goes further: natural persons are replaced by stable
pseudonyms before it is written (`secop.privacy.pseudonymize`, the same rule in
Python, tested against the same cases as the macro), so the repository holds
no real person's name or ID.

## Consequences

Some organisations with unusual names are masked (a safe error). An end-to-end
test runs the pipeline on the real sample and fails if any person's document or
full name appears in any exported file, Parquet included.
