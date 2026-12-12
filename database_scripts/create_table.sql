-- 1. Tabla central de usuarios (vinculada con Supabase Auth)
CREATE TABLE public."Users" (
    "UUID" uuid NOT NULL PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    name text NOT NULL,
    email text NOT NULL UNIQUE,
    role text NOT NULL
);

-- 2. Tabla de médicos
CREATE TABLE public."Doctor" (
    "UUID" uuid NOT NULL PRIMARY KEY REFERENCES public."Users"("UUID") ON DELETE CASCADE,
    nom text NOT NULL,
    email text NOT NULL UNIQUE
);

-- 3. Tabla de pacientes
CREATE TABLE public."Patient" (
    "UUID" uuid NOT NULL PRIMARY KEY REFERENCES public."Users"("UUID") ON DELETE CASCADE,
    name text NOT NULL,
    email text NOT NULL UNIQUE
);

-- 4. Tabla de historial / registros del paciente
CREATE TABLE public."LogPatient" (
    "UUID" uuid NOT NULL REFERENCES public."Patient"("UUID") ON DELETE CASCADE,
    datetime timestamptz NOT NULL DEFAULT now(),

    -- Sustituye o añade aquí las columnas específicas de estado del paciente:

    PRIMARY KEY ("UUID", datetime)
);

-- 5. Tabla intermedia de asignación Médico - Paciente
CREATE TABLE public."Doc-Patient" (
    "UUID_DOC" uuid NOT NULL REFERENCES public."Doctor"("UUID") ON DELETE CASCADE,
    "UUID_Patient" uuid NOT NULL REFERENCES public."Patient"("UUID") ON DELETE CASCADE,
    starttime timestamptz NOT NULL DEFAULT now(),
    endtime timestamptz NULL,

    -- Se incluye starttime en la PK para permitir historiales múltiples entre el mismo doctor y paciente
    PRIMARY KEY ("UUID_DOC", "UUID_Patient", starttime)
);


- ============================================================================
-- 1. ACTIVAR RLS EN TODAS LAS TABLAS
-- ============================================================================
ALTER TABLE public."Users" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Doctor" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Patient" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."LogPatient" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."Doc-Patient" ENABLE ROW LEVEL SECURITY;


-- ============================================================================
-- 2. POLÍTICAS PARA "Users"
-- ============================================================================
-- Cada usuario puede ver y actualizar únicamente su propio registro
CREATE POLICY "Users: ver propio perfil"
ON public."Users" FOR SELECT
USING (auth.uid() = "UUID");

CREATE POLICY "Users: actualizar propio perfil"
ON public."Users" FOR UPDATE
USING (auth.uid() = "UUID");


-- ============================================================================
-- 3. POLÍTICAS PARA "Doctor"
-- ============================================================================
-- El médico puede gestionar su propio perfil
CREATE POLICY "Doctor: gestionar propio perfil"
ON public."Doctor" FOR ALL
USING (auth.uid() = "UUID");

-- Los pacientes pueden ver los datos de los médicos que los atienden (o han atendido)
CREATE POLICY "Doctor: visible para sus pacientes"
ON public."Doctor" FOR SELECT
USING (
    EXISTS (
        SELECT 1 FROM public."Doc-Patient" dp
        WHERE dp."UUID_DOC" = public."Doctor"."UUID"
          AND dp."UUID_Patient" = auth.uid()
    )
);


-- ============================================================================
-- 4. POLÍTICAS PARA "Patient"
-- ============================================================================
-- El paciente puede ver y editar su propia ficha
CREATE POLICY "Patient: gestionar propio perfil"
ON public."Patient" FOR ALL
USING (auth.uid() = "UUID");

-- Un médico puede ver la ficha de sus pacientes asignados
CREATE POLICY "Patient: visible para su doctor"
ON public."Patient" FOR SELECT
USING (
    EXISTS (
        SELECT 1 FROM public."Doc-Patient" dp
        WHERE dp."UUID_Patient" = public."Patient"."UUID"
          AND dp."UUID_DOC" = auth.uid()
    )
);


-- ============================================================================
-- 5. POLÍTICAS PARA "Doc-Patient" (Asignaciones)
-- ============================================================================
-- Tanto el médico como el paciente involucrados pueden ver la asignación
CREATE POLICY "Doc-Patient: ver propias asignaciones"
ON public."Doc-Patient" FOR SELECT
USING (
    auth.uid() = "UUID_DOC" OR auth.uid() = "UUID_Patient"
);

-- Solo el médico puede crear o cerrar (actualizar endtime) una asignación
CREATE POLICY "Doc-Patient: doctor crea asignacion"
ON public."Doc-Patient" FOR INSERT
WITH CHECK (auth.uid() = "UUID_DOC");

CREATE POLICY "Doc-Patient: doctor actualiza asignacion"
ON public."Doc-Patient" FOR UPDATE
USING (auth.uid() = "UUID_DOC");


-- ============================================================================
-- 6. POLÍTICAS PARA "LogPatient" (Datos clínicos sensibles)
-- ============================================================================
-- El paciente puede ver sus propios registros e insertar nuevos (ej. desde una app/wearable)
CREATE POLICY "LogPatient: paciente lee sus registros"
ON public."LogPatient" FOR SELECT
USING (auth.uid() = "UUID");

CREATE POLICY "LogPatient: paciente inserta sus registros"
ON public."LogPatient" FOR INSERT
WITH CHECK (auth.uid() = "UUID");

-- Un médico puede leer el historial de un paciente SOLO si tiene una relación ACTIVA (endtime IS NULL)
CREATE POLICY "LogPatient: doctor lee registros de pacientes activos"
ON public."LogPatient" FOR SELECT
USING (
    EXISTS (
        SELECT 1 FROM public."Doc-Patient" dp
        WHERE dp."UUID_Patient" = public."LogPatient"."UUID"
          AND dp."UUID_DOC" = auth.uid()
          AND dp.endtime IS NULL
    )
);


-- 1. Dar permisos de lectura/escritura a los roles de la API de Supabase
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT ALL ON ALL TABLES IN SCHEMA public TO anon, authenticated;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated;

-- 2. Desactivar RLS en tus tablas para que no bloquee inserciones durante el hackathon
ALTER TABLE public."Users" DISABLE ROW LEVEL SECURITY;
ALTER TABLE public."Doctor" DISABLE ROW LEVEL SECURITY;
ALTER TABLE public."Patient" DISABLE ROW LEVEL SECURITY;
ALTER TABLE public."LogPatient" DISABLE ROW LEVEL SECURITY;
ALTER TABLE public."Doc-Patient" DISABLE ROW LEVEL SECURITY;



