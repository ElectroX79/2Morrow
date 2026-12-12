-- ============================================================================
-- Kairos · migración NO destructiva (se puede ejecutar sobre la base actual sin borrar usuarios)
-- Añade: Family-Patient (familia), Ficha (datos clínicos que edita la unidad) y Mensaje (familia/unidad -> paciente).
-- Es idempotente: se puede ejecutar varias veces. Las mismas sentencias están al final de create_table.sql.
-- ============================================================================

-- 1. TABLAS ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public."Family-Patient" (
    "UUID_FAM" uuid NOT NULL REFERENCES public."Users"("UUID") ON DELETE CASCADE,
    "UUID_Patient" uuid NOT NULL REFERENCES public."Patient"("UUID") ON DELETE CASCADE,
    relacion text NOT NULL DEFAULT 'Familiar',
    comparte_prevision boolean NOT NULL DEFAULT true,   -- previsión de mañana, cómo ayudar y avisos
    comparte_notas boolean NOT NULL DEFAULT true,       -- notas del día que el paciente marca como compartidas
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

-- 2. PERMISOS Y RLS ----------------------------------------------------------
GRANT ALL ON public."Family-Patient", public."Ficha", public."Mensaje" TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;
ALTER TABLE public."Family-Patient" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Ficha" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Mensaje" ENABLE ROW LEVEL SECURITY;

-- 3. POLÍTICAS ---------------------------------------------------------------
-- Family-Patient: el paciente gestiona sus vínculos; el familiar ve los suyos.
DROP POLICY IF EXISTS "FamPat: paciente gestiona sus familiares" ON public."Family-Patient";
CREATE POLICY "FamPat: paciente gestiona sus familiares" ON public."Family-Patient" FOR ALL
USING (auth.uid() = "UUID_Patient") WITH CHECK (auth.uid() = "UUID_Patient");
DROP POLICY IF EXISTS "FamPat: familiar ve sus vinculos" ON public."Family-Patient";
CREATE POLICY "FamPat: familiar ve sus vinculos" ON public."Family-Patient" FOR SELECT USING (auth.uid() = "UUID_FAM");

-- Users: el paciente puede buscar cuentas de familiar (para añadirlas por correo) y el familiar ve a sus pacientes.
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

-- LogPatient: el familiar SOLO lee lo compartido (previsión/avisos y notas compartidas). Nunca síntomas ni gastos.
DROP POLICY IF EXISTS "LogPatient: familiar lee lo compartido" ON public."LogPatient";
CREATE POLICY "LogPatient: familiar lee lo compartido" ON public."LogPatient" FOR SELECT
USING (EXISTS (
    SELECT 1 FROM public."Family-Patient" fp
    WHERE fp."UUID_Patient" = public."LogPatient"."UUID" AND fp."UUID_FAM" = auth.uid() AND fp.endtime IS NULL
      AND ((public."LogPatient".event_type IN ('prevision', 'aviso') AND fp.comparte_prevision)
        OR (public."LogPatient".event_type = 'nota' AND fp.comparte_notas
            AND coalesce((public."LogPatient".data ->> 'compartir')::boolean, false)))
));

-- Ficha: la edita el médico con vínculo activo; el paciente solo la lee.
DROP POLICY IF EXISTS "Ficha: medico gestiona fichas de sus pacientes" ON public."Ficha";
CREATE POLICY "Ficha: medico gestiona fichas de sus pacientes" ON public."Ficha" FOR ALL
USING (EXISTS (SELECT 1 FROM public."Doc-Patient" dp WHERE dp."UUID_Patient" = public."Ficha"."UUID_Patient"
               AND dp."UUID_DOC" = auth.uid() AND dp.endtime IS NULL))
WITH CHECK (EXISTS (SELECT 1 FROM public."Doc-Patient" dp WHERE dp."UUID_Patient" = public."Ficha"."UUID_Patient"
                    AND dp."UUID_DOC" = auth.uid() AND dp.endtime IS NULL));
DROP POLICY IF EXISTS "Ficha: paciente lee su ficha" ON public."Ficha";
CREATE POLICY "Ficha: paciente lee su ficha" ON public."Ficha" FOR SELECT USING (auth.uid() = "UUID_Patient");

-- Mensaje: solo entre personas vinculadas (médico-paciente o familiar-paciente activos). Lee quien envía o recibe.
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
