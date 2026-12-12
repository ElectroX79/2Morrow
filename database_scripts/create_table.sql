-- Limpiar tablas previas si existen
DROP TABLE IF EXISTS public."Doc-Patient", public."LogPatient", public."Patient", public."Doctor", public."Users" CASCADE;

-- ============================================================================
-- 1. CREACIÓN DE TABLAS
-- ============================================================================
CREATE TABLE public."Users" (
    "UUID" uuid NOT NULL PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    name text NOT NULL,
    email text NOT NULL UNIQUE,
    role text NOT NULL -- 'Doctor', 'Paciente', 'Familiar'
);

CREATE TABLE public."Doctor" (
    "UUID" uuid NOT NULL PRIMARY KEY REFERENCES public."Users"("UUID") ON DELETE CASCADE
);

CREATE TABLE public."Patient" (
    "UUID" uuid NOT NULL PRIMARY KEY REFERENCES public."Users"("UUID") ON DELETE CASCADE
);

CREATE TABLE public."LogPatient" (
    "UUID" uuid NOT NULL REFERENCES public."Patient"("UUID") ON DELETE CASCADE,
    datetime timestamptz NOT NULL DEFAULT now(),
    event_type text NOT NULL DEFAULT 'vitals',
    data jsonb NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY ("UUID", datetime)
);

CREATE TABLE public."Doc-Patient" (
    "UUID_DOC" uuid NOT NULL REFERENCES public."Doctor"("UUID") ON DELETE CASCADE,
    "UUID_Patient" uuid NOT NULL REFERENCES public."Patient"("UUID") ON DELETE CASCADE,
    starttime timestamptz NOT NULL DEFAULT now(),
    endtime timestamptz NULL,
    PRIMARY KEY ("UUID_DOC", "UUID_Patient", starttime)
);

-- ============================================================================
-- 2. PERMISOS BASE Y ACTIVACIÓN DE RLS
-- ============================================================================
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT ALL ON ALL TABLES IN SCHEMA public TO anon, authenticated;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated;

ALTER TABLE public."Users" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Doctor" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Patient" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."LogPatient" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Doc-Patient" ENABLE ROW LEVEL SECURITY;

-- ============================================================================
-- 3. POLÍTICAS RLS
-- ============================================================================
-- Users
CREATE POLICY "Users: insertar propio perfil" ON public."Users" FOR INSERT WITH CHECK (auth.uid() = "UUID");
CREATE POLICY "Users: ver propio perfil" ON public."Users" FOR SELECT USING (auth.uid() = "UUID");
CREATE POLICY "Users: actualizar propio perfil" ON public."Users" FOR UPDATE USING (auth.uid() = "UUID");

CREATE POLICY "Users: doctor ve perfiles de pacientes" ON public."Users" FOR SELECT
USING (role = 'Paciente' AND EXISTS (SELECT 1 FROM public."Doctor" d WHERE d."UUID" = auth.uid()));

CREATE POLICY "Users: paciente ve perfil de su doctor" ON public."Users" FOR SELECT
USING (EXISTS (
    SELECT 1 FROM public."Doc-Patient" dp
    WHERE dp."UUID_DOC" = public."Users"."UUID" AND dp."UUID_Patient" = auth.uid()
));

-- Doctor & Patient
CREATE POLICY "Doctor: gestionar propio registro" ON public."Doctor" FOR ALL USING (auth.uid() = "UUID");
CREATE POLICY "Patient: gestionar propio registro" ON public."Patient" FOR ALL USING (auth.uid() = "UUID");
CREATE POLICY "Patient: doctor ve pacientes" ON public."Patient" FOR SELECT
USING (EXISTS (SELECT 1 FROM public."Doctor" d WHERE d."UUID" = auth.uid()));

-- Doc-Patient
CREATE POLICY "Doc-Patient: ver propias asignaciones" ON public."Doc-Patient" FOR SELECT
USING (auth.uid() = "UUID_DOC" OR auth.uid() = "UUID_Patient");

CREATE POLICY "Doc-Patient: doctor crea asignacion" ON public."Doc-Patient" FOR INSERT
WITH CHECK (auth.uid() = "UUID_DOC");

CREATE POLICY "Doc-Patient: doctor actualiza asignacion" ON public."Doc-Patient" FOR UPDATE
USING (auth.uid() = "UUID_DOC");

-- LogPatient
CREATE POLICY "LogPatient: paciente lee sus registros" ON public."LogPatient" FOR SELECT USING (auth.uid() = "UUID");
CREATE POLICY "LogPatient: paciente inserta sus registros" ON public."LogPatient" FOR INSERT WITH CHECK (auth.uid() = "UUID");

CREATE POLICY "LogPatient: doctor lee registros de pacientes activos" ON public."LogPatient" FOR SELECT
USING (EXISTS (
    SELECT 1 FROM public."Doc-Patient" dp
    WHERE dp."UUID_Patient" = public."LogPatient"."UUID"
      AND dp."UUID_DOC" = auth.uid()
      AND dp.endtime IS NULL
));