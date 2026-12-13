-- ============================================================================
-- Kairos · NON-destructive migration (can be run against the current database without deleting users)
-- Adds: Family-Patient (family), Ficha (clinical data edited by the unit) and Mensaje (family/unit -> patient).
-- It is idempotent: it can be run several times. The same statements are at the end of create_table.sql.
-- ============================================================================

-- 1. TABLES ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public."Family-Patient" (
    "UUID_FAM" uuid NOT NULL REFERENCES public."Users"("UUID") ON DELETE CASCADE,
    "UUID_Patient" uuid NOT NULL REFERENCES public."Patient"("UUID") ON DELETE CASCADE,
    relacion text NOT NULL DEFAULT 'Familiar',
    comparte_prevision boolean NOT NULL DEFAULT true,   -- tomorrow's prediction, how to help and alerts
    comparte_notas boolean NOT NULL DEFAULT true,       -- notes of the day that the patient marks as shared
    starttime timestamptz NOT NULL DEFAULT now(),
    endtime timestamptz NULL,
    PRIMARY KEY ("UUID_FAM", "UUID_Patient", starttime)
);

CREATE TABLE IF NOT EXISTS public."Ficha" (
    "UUID_Patient" uuid NOT NULL PRIMARY KEY REFERENCES public."Patient"("UUID") ON DELETE CASCADE,
    data jsonb NOT NULL DEFAULT '{}'::jsonb,            -- tipo_em, anio_dx, tratamiento, edss, comorbilidades, barthel, hads, episodios, notas
    updated_by uuid NULL REFERENCES public."Doctor"("UUID") ON DELETE SET NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public."Mensaje" (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    de uuid NOT NULL REFERENCES public."Users"("UUID") ON DELETE CASCADE,
    para uuid NOT NULL REFERENCES public."Users"("UUID") ON DELETE CASCADE,
    texto text NOT NULL CHECK (char_length(texto) <= 500),
    creado timestamptz NOT NULL DEFAULT now(),
    leido boolean NOT NULL DEFAULT false
);

-- 2. PERMISSIONS AND RLS ------------------------------------------------------
GRANT ALL ON public."Family-Patient", public."Ficha", public."Mensaje" TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;
ALTER TABLE public."Family-Patient" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Ficha" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Mensaje" ENABLE ROW LEVEL SECURITY;

-- 3. POLICIES ---------------------------------------------------------------
-- Family-Patient: the patient manages their links; the family member sees their own.
DROP POLICY IF EXISTS "FamPat: paciente gestiona sus familiares" ON public."Family-Patient";
CREATE POLICY "FamPat: paciente gestiona sus familiares" ON public."Family-Patient" FOR ALL
USING (auth.uid() = "UUID_Patient") WITH CHECK (auth.uid() = "UUID_Patient");
DROP POLICY IF EXISTS "FamPat: familiar ve sus vinculos" ON public."Family-Patient";
CREATE POLICY "FamPat: familiar ve sus vinculos" ON public."Family-Patient" FOR SELECT USING (auth.uid() = "UUID_FAM");

-- Users: the patient can look up family member accounts (to add them by email) and the family member sees their patients.
DROP POLICY IF EXISTS "Users: paciente ve perfiles de familiares" ON public."Users";
CREATE POLICY "Users: paciente ve perfiles de familiares" ON public."Users" FOR SELECT
USING (role = 'Familiar' AND EXISTS (SELECT 1 FROM public."Patient" p WHERE p."UUID" = auth.uid()));
DROP POLICY IF EXISTS "Users: familiar ve a sus pacientes" ON public."Users";
CREATE POLICY "Users: familiar ve a sus pacientes" ON public."Users" FOR SELECT
USING (EXISTS (SELECT 1 FROM public."Family-Patient" fp
               WHERE fp."UUID_Patient" = public."Users"."UUID" AND fp."UUID_FAM" = auth.uid() AND fp.endtime IS NULL));
DROP POLICY IF EXISTS "Users: paciente ve a quien le escribe" ON public."Users";
CREATE POLICY "Users: paciente ve a quien le escribe" ON public."Users" FOR SELECT
USING (EXISTS (SELECT 1 FROM public."Mensaje" m WHERE m.de = public."Users"."UUID" AND m.para = auth.uid()));

-- LogPatient: the family member ONLY reads what is shared (prediction/alerts and shared notes). Never symptoms or expenses.
DROP POLICY IF EXISTS "LogPatient: familiar lee lo compartido" ON public."LogPatient";
CREATE POLICY "LogPatient: familiar lee lo compartido" ON public."LogPatient" FOR SELECT
USING (EXISTS (
    SELECT 1 FROM public."Family-Patient" fp
    WHERE fp."UUID_Patient" = public."LogPatient"."UUID" AND fp."UUID_FAM" = auth.uid() AND fp.endtime IS NULL
      AND ((public."LogPatient".event_type IN ('prevision', 'aviso') AND fp.comparte_prevision)
        OR (public."LogPatient".event_type = 'nota' AND fp.comparte_notas
            AND coalesce((public."LogPatient".data ->> 'compartir')::boolean, false)))
));

-- Ficha: edited by the doctor with an active link; the patient only reads it.
DROP POLICY IF EXISTS "Ficha: medico gestiona fichas de sus pacientes" ON public."Ficha";
CREATE POLICY "Ficha: medico gestiona fichas de sus pacientes" ON public."Ficha" FOR ALL
USING (EXISTS (SELECT 1 FROM public."Doc-Patient" dp WHERE dp."UUID_Patient" = public."Ficha"."UUID_Patient"
               AND dp."UUID_DOC" = auth.uid() AND dp.endtime IS NULL))
WITH CHECK (EXISTS (SELECT 1 FROM public."Doc-Patient" dp WHERE dp."UUID_Patient" = public."Ficha"."UUID_Patient"
                    AND dp."UUID_DOC" = auth.uid() AND dp.endtime IS NULL));
DROP POLICY IF EXISTS "Ficha: paciente lee su ficha" ON public."Ficha";
CREATE POLICY "Ficha: paciente lee su ficha" ON public."Ficha" FOR SELECT USING (auth.uid() = "UUID_Patient");

-- Mensaje: only between linked people (active doctor-patient or family member-patient). Read by whoever sends or receives.
DROP POLICY IF EXISTS "Mensaje: leer propios" ON public."Mensaje";
CREATE POLICY "Mensaje: leer propios" ON public."Mensaje" FOR SELECT USING (auth.uid() = de OR auth.uid() = para);
DROP POLICY IF EXISTS "Mensaje: marcar leido" ON public."Mensaje";
CREATE POLICY "Mensaje: marcar leido" ON public."Mensaje" FOR UPDATE USING (auth.uid() = para);
DROP POLICY IF EXISTS "Mensaje: enviar a vinculados" ON public."Mensaje";
CREATE POLICY "Mensaje: enviar a vinculados" ON public."Mensaje" FOR INSERT
WITH CHECK (auth.uid() = de AND (
    EXISTS (SELECT 1 FROM public."Doc-Patient" dp WHERE dp.endtime IS NULL
            AND ((dp."UUID_DOC" = de AND dp."UUID_Patient" = para) OR (dp."UUID_DOC" = para AND dp."UUID_Patient" = de)))
 OR EXISTS (SELECT 1 FROM public."Family-Patient" fp WHERE fp.endtime IS NULL
            AND ((fp."UUID_FAM" = de AND fp."UUID_Patient" = para) OR (fp."UUID_FAM" = para AND fp."UUID_Patient" = de)))
));
