-- geo.mastr_units
-- Canonical MaStR unit-table bootstrap; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS geo;

CREATE TABLE IF NOT EXISTS geo.mastr_units (
    "MaStR-Nr. der Einheit" text NOT NULL,
    "Anzeige-Name der Einheit" text,
    "Betriebs-Status" text,
    "Energieträger" text,
    "Bruttoleistung der Einheit" text,
    "Nettonennleistung der Einheit" text,
    "Inbetriebnahmedatum der Einheit" text,
    "Inbetriebnahmedatum der Einheit am aktuellen Standort" text,
    "Registrierungsdatum der Einheit" text,
    "Bundesland" text,
    "Postleitzahl" text,
    "Ort" text,
    "Straße" text,
    "Hausnummer" text,
    "Gemarkung" text,
    "Flurstück" text,
    "Gemeindeschlüssel" text,
    "Gemeinde" text,
    "Landkreis" text,
    "Koordinate: Breitengrad (WGS84)" numeric,
    "Koordinate: Längengrad (WGS84)" numeric,
    "Überwiegende Nutzungsart der Fläche vor Errichtung" text,
    "Bereich der überwiegenden Nutzungsart der Fläche vor Errichtu" text,
    "Größe der in Anspruch genommenen Fläche in Hektar" text,
    "Zusätzliche Merkmale der Fläche und der aktuellen Flächennut" text,
    "Technologie der Stromerzeugung" text,
    "Volleinspeisung oder Teileinspeisung" text,
    "Art der Solaranlage" text,
    "Anzahl der Solar-Module" text,
    "Hauptausrichtung der Solar-Module" text,
    "Hauptneigungswinkel der Solar-Module" text,
    "Nutzungsbereich des Gebäudes mit Solaranlage" text,
    "Name des Solarparks" text,
    "Lichte Höhe in Meter" text,
    "Name des Windparks" text,
    "Wind an Land oder auf See" text,
    "Nabenhöhe der Windenergieanlage" text,
    "Rotordurchmesser der Windenergieanlage" text,
    "Hersteller der Windenergieanlage" text,
    "Typenbezeichnung" text,
    "Hauptbrennstoff der Einheit" text,
    "MaStR-Nr. der Speichereinheit" text,
    "Speichertechnologie" text,
    "Nutzbare Speicherkapazität in kWh" text,
    "Letzte Aktualisierung" text,
    "Datum der endgültigen Stilllegung" text,
    "Datum der geplanten Inbetriebnahme" text,
    "Name des Anlagenbetreibers (nur Org.)" text,
    U&"\0009MaStR-Nr. des Anlagenbetreibers" text,
    "MaStR-Nr. der Genehmigung" text,
    "Name des Anschluss-Netzbetreibers" text,
    "MaStR-Nr. des Anschluss-Netzbetreibers" text,
    "Netzbetreiberprüfung" text,
    "Spannungsebene" text,
    "MaStR-Nr. der Lokation" text,
    "MaStR-Nr. der EEG-Anlage" text,
    "EEG-Anlagenschlüssel" text,
    "Inbetriebnahmedatum der EEG-Anlage" text,
    "Installierte Leistung der EEG-Anlage" text,
    "Zuschlagnummer (EEG/KWK-Ausschreibung)" text,
    "MaStR-Nr. der KWK-Anlage" text,
    "Inbetriebnahmedatum der KWK-Anlage" text,
    "Elektrische KWK-Leistung" text,
    "Thermische Nutzleistung in kW" text,
    CONSTRAINT pk_geo_mastr_units PRIMARY KEY ("MaStR-Nr. der Einheit")
);

DO $contract$
DECLARE
    expected_column_names text[] := ARRAY[
        'MaStR-Nr. der Einheit',
        'Anzeige-Name der Einheit',
        'Betriebs-Status',
        'Energieträger',
        'Bruttoleistung der Einheit',
        'Nettonennleistung der Einheit',
        'Inbetriebnahmedatum der Einheit',
        'Inbetriebnahmedatum der Einheit am aktuellen Standort',
        'Registrierungsdatum der Einheit',
        'Bundesland',
        'Postleitzahl',
        'Ort',
        'Straße',
        'Hausnummer',
        'Gemarkung',
        'Flurstück',
        'Gemeindeschlüssel',
        'Gemeinde',
        'Landkreis',
        'Koordinate: Breitengrad (WGS84)',
        'Koordinate: Längengrad (WGS84)',
        'Überwiegende Nutzungsart der Fläche vor Errichtung',
        'Bereich der überwiegenden Nutzungsart der Fläche vor Errichtu',
        'Größe der in Anspruch genommenen Fläche in Hektar',
        'Zusätzliche Merkmale der Fläche und der aktuellen Flächennut',
        'Technologie der Stromerzeugung',
        'Volleinspeisung oder Teileinspeisung',
        'Art der Solaranlage',
        'Anzahl der Solar-Module',
        'Hauptausrichtung der Solar-Module',
        'Hauptneigungswinkel der Solar-Module',
        'Nutzungsbereich des Gebäudes mit Solaranlage',
        'Name des Solarparks',
        'Lichte Höhe in Meter',
        'Name des Windparks',
        'Wind an Land oder auf See',
        'Nabenhöhe der Windenergieanlage',
        'Rotordurchmesser der Windenergieanlage',
        'Hersteller der Windenergieanlage',
        'Typenbezeichnung',
        'Hauptbrennstoff der Einheit',
        'MaStR-Nr. der Speichereinheit',
        'Speichertechnologie',
        'Nutzbare Speicherkapazität in kWh',
        'Letzte Aktualisierung',
        'Datum der endgültigen Stilllegung',
        'Datum der geplanten Inbetriebnahme',
        'Name des Anlagenbetreibers (nur Org.)',
        U&'\0009MaStR-Nr. des Anlagenbetreibers',
        'MaStR-Nr. der Genehmigung',
        'Name des Anschluss-Netzbetreibers',
        'MaStR-Nr. des Anschluss-Netzbetreibers',
        'Netzbetreiberprüfung',
        'Spannungsebene',
        'MaStR-Nr. der Lokation',
        'MaStR-Nr. der EEG-Anlage',
        'EEG-Anlagenschlüssel',
        'Inbetriebnahmedatum der EEG-Anlage',
        'Installierte Leistung der EEG-Anlage',
        'Zuschlagnummer (EEG/KWK-Ausschreibung)',
        'MaStR-Nr. der KWK-Anlage',
        'Inbetriebnahmedatum der KWK-Anlage',
        'Elektrische KWK-Leistung',
        'Thermische Nutzleistung in kW'
    ]::text[];
    expected_columns text[];
    actual_relation_kind "char";
    actual_columns text[];
    actual_primary_key text[];
BEGIN
    SELECT array_agg(
        format(
            '%s:%s:%s',
            expected_name,
            CASE
                WHEN ordinal_position IN (20, 21) THEN 'numeric'
                ELSE 'text'
            END,
            CASE WHEN ordinal_position = 1 THEN 'NO' ELSE 'YES' END
        )
        ORDER BY ordinal_position
    )
    INTO expected_columns
    FROM unnest(expected_column_names)
        WITH ORDINALITY AS expected(expected_name, ordinal_position);

    SELECT relation.relkind
    INTO actual_relation_kind
    FROM pg_class AS relation
    JOIN pg_namespace AS relation_schema
      ON relation_schema.oid = relation.relnamespace
    WHERE relation_schema.nspname = 'geo'
      AND relation.relname = 'mastr_units';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'geo.mastr_units must be an ordinary table, found relkind %.',
            actual_relation_kind;
    END IF;

    SELECT array_agg(
        format(
            '%s:%s:%s',
            attribute.attname,
            pg_catalog.format_type(attribute.atttypid, attribute.atttypmod),
            CASE WHEN attribute.attnotnull THEN 'NO' ELSE 'YES' END
        )
        ORDER BY attribute.attnum
    )
    INTO actual_columns
    FROM pg_attribute AS attribute
    WHERE attribute.attrelid = 'geo.mastr_units'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM expected_columns THEN
        RAISE EXCEPTION
            'geo.mastr_units column contract mismatch: %',
            actual_columns;
    END IF;

    SELECT array_agg(attribute.attname ORDER BY key_column.ordinality)
    INTO actual_primary_key
    FROM pg_constraint AS constraint_record
    CROSS JOIN LATERAL unnest(constraint_record.conkey)
        WITH ORDINALITY AS key_column(attnum, ordinality)
    JOIN pg_attribute AS attribute
      ON attribute.attrelid = constraint_record.conrelid
     AND attribute.attnum = key_column.attnum
    WHERE constraint_record.conrelid = 'geo.mastr_units'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM
            ARRAY['MaStR-Nr. der Einheit']::text[] THEN
        RAISE EXCEPTION
            'geo.mastr_units primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE geo.mastr_units IS
    'Imported MaStR unit data with location, asset, and coordinate information.';

COMMIT;
