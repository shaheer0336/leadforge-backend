-- Module 08 — discovered_businesses + leads enrichment columns

alter table leads
    add column if not exists phone text,
    add column if not exists rating numeric(3, 1),
    add column if not exists place_id text;

create unique index if not exists uq_leads_client_email
    on leads (client_id, email)
    where email is not null;

create table if not exists discovered_businesses (
    id uuid primary key default gen_random_uuid(),
    client_id uuid not null references clients(id) on delete cascade,
    vertical_id uuid references verticals(id) on delete set null,
    job_id uuid not null references jobs(id) on delete cascade,
    company_name text not null,
    contact_name text,
    email citext,
    phone text,
    domain text,
    website text,
    location text,
    rating numeric(3, 1),
    place_id text,
    source text not null,
    search_query text,
    promoted_to_lead_id uuid references leads(id) on delete set null,
    created_at timestamptz not null default now()
);

create index if not exists idx_discovered_client_id on discovered_businesses(client_id);
create index if not exists idx_discovered_vertical_id on discovered_businesses(vertical_id);
create index if not exists idx_discovered_job_id on discovered_businesses(job_id);
create index if not exists idx_discovered_created_at on discovered_businesses(created_at desc);

create unique index if not exists uq_discovered_job_place_id
    on discovered_businesses(job_id, place_id)
    where place_id is not null;
