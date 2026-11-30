import psycopg2
import border_extract_
import create_table_

def getTableName(schema , tableName):
    return (schema+"." if schema else "") + tableName

def get_extraction_distance(
    conf,
    operation,
    countryCodes,
    theme = None
):
    operation_conf = None
    if theme is None :
        operation_conf = conf['data']['operation'][operation]
    else :
        operation_conf = conf['data']['operation'][operation]['themes'][theme]

    distance = operation_conf['extraction_distance']['default']
    for country in  countryCodes:
        if country in operation_conf['extraction_distance'] :
            countryDist = operation_conf['extraction_distance'][country]
            if countryDist > distance:
                distance = countryDist
    return distance

def extract(
    conf,
    mcd,
    theme,
    tables,
    countryCodes,
    suffix,   
    fromRef,
    reset,
    verbose
):
    borderCountryCode = None
    boundaryType = None
    extract_all_countries = False
    source = "ref" if fromRef else None
    distance = get_extraction_distance(conf, "net_matching", countryCodes, theme)

    border_extract_.run(conf, mcd, theme, tables, distance, countryCodes, borderCountryCode, boundaryType, suffix, extract_all_countries, source, reset, verbose)


def removeDataOutOfUpArea(
    conf,
    theme,
    tables,
    suffix,
    existing_ids,
    existing_w_ids
):
    conn = psycopg2.connect(    user = conf['db']['user'],
                                password = conf['db']['pwd'],
                                host = conf['db']['host'],
                                port = conf['db']['port'],
                                database = conf['db']['name'])
    cursor = conn.cursor()

    print("REMOVING DATA OUT OF UPDATE AREAS...", flush=True)

    working_schema = conf['data']['themes'][theme]['w_schema']
    id_field = conf['data']['common_fields']['id']
    geometry_field = conf['data']['common_fields']['geometry']

    if not tables:
            tables = conf['data']['themes'][theme]['tables']
            
    for tb in tables:
        wTableName = create_table_.getWorkingTablename(conf, theme, tb, suffix)
        wIdsTableName = create_table_.getWorkingIdsTablename(conf, theme, tb, suffix)
        areaTableName = getTableName(working_schema, tb + conf['data']['update']['area_suffix'])

        ids = list(existing_ids.get(tb, set()))

        # suppression des objets hors zone
        query = f"""
            DELETE FROM {wTableName} AS obj
            WHERE NOT ST_Intersects(
                obj.{geometry_field},
                (
                    SELECT ST_Union({geometry_field})
                    FROM {areaTableName}
                )
            )
            AND NOT (obj.{id_field} = ANY(%s::uuid[]))
            RETURNING obj.{id_field}
        """

        print(u'query: {}'.format(query[:500]), flush=True)

        try:
            cursor.execute(query, (ids,))
        except Exception as e:
            conn.rollback()
            print(e)
            raise

        deleted_ids = {row[0] for row in cursor.fetchall()}

        # suppression des id des objets hors zone
        ids_to_remove = (deleted_ids - existing_w_ids.get(tb, set()))
        if ids_to_remove:
            query_ids = f"""
                DELETE FROM {wIdsTableName}
                WHERE {id_field} = ANY(%s::uuid[])
            """

            print(u'query: {}'.format(query_ids[:500]), flush=True)

            try:
                cursor.execute(query_ids,(list(ids_to_remove),))
            except psycopg2.Error as e:
                conn.rollback()
                print(e)
                raise

    conn.commit()


def reserveDataOutOfUpArea(
    conf,
    mcd,
    theme,
    tables,
    suffix,
    existing_ids
):
    conn = psycopg2.connect(    user = conf['db']['user'],
                                password = conf['db']['pwd'],
                                host = conf['db']['host'],
                                port = conf['db']['port'],
                                database = conf['db']['name'])
    cursor = conn.cursor()

    print("REMOVING DATA OUT OF UPDATE AREAS...", flush=True)

    working_schema = conf['data']['themes'][theme]['w_schema']
    geometry_field = conf['data']['common_fields']['geometry']
    id_field = conf['data']['common_fields']['id']

    if not tables:
            tables = conf['data']['themes'][theme]['tables']
            
    for tb in tables:
        wOutOfUpdateAreasTableName = create_table_.createWorkingOutOfUpdateAreasTablename(conf, mcd, theme, tb, suffix)
        wTableName = create_table_.getWorkingTablename(conf, theme, tb, suffix)
        areaTableName = getTableName(working_schema, tb + conf['data']['update']['area_suffix'])

        ids = list(existing_ids.get(tb, set()))

        query = f"""
            WITH deleted AS (
                DELETE FROM {wTableName} AS obj
                WHERE NOT ST_Intersects(
                    obj.{geometry_field},
                    (
                        SELECT ST_Union({geometry_field})
                        FROM {areaTableName}
                    )
                )
                AND NOT (obj.{id_field} = ANY(%s::uuid[]))
                RETURNING *
            )
            INSERT INTO {wOutOfUpdateAreasTableName}
            SELECT *
            FROM deleted
        """

        print(u'query: {}'.format(query[:500]), flush=True)

        try:
            cursor.execute(query, (ids,))
        except psycopg2.Error as e:
            conn.rollback()
            print(e)
            raise

    conn.commit()

def run(
    conf,
    mcd,
    theme,
    tables,
    countryCodes,
    suffix,   
    fromRef,
    reset,
    reserve_ofua,
    verbose
):
    if not tables:
        tables = conf['data']['themes'][theme]['tables']

    # Mémoriser les identifiants présents avant l'extraction
    existing_ids = {}
    existing_w_ids = {}

    if not reset:
        conn = psycopg2.connect(
            user=conf['db']['user'],
            password=conf['db']['pwd'],
            host=conf['db']['host'],
            port=conf['db']['port'],
            database=conf['db']['name']
        )

        try:
            with conn.cursor() as cursor:
                id_field = conf['data']['common_fields']['id']

                for tb in tables:
                    wTableName = create_table_.getWorkingTablename(conf, theme, tb, suffix)
                    wIdsTableName = create_table_.getWorkingIdsTablename(conf, theme, tb, suffix)

                    cursor.execute(f"SELECT {id_field} FROM {wTableName}")
                    existing_ids[tb] = {row[0] for row in cursor.fetchall()}

                    if not reserve_ofua:
                        cursor.execute(f"SELECT {id_field} FROM {wIdsTableName}")
                        existing_w_ids[tb] = {row[0] for row in cursor.fetchall()}
        finally:
            conn.close()

    #--
    extract(conf, mcd, theme, tables, countryCodes, suffix, fromRef, reset, verbose)

    if reserve_ofua:
        reserveDataOutOfUpArea(conf, mcd, theme, tables, suffix, existing_ids)
    else:
        removeDataOutOfUpArea(conf, theme, tables, suffix, existing_ids, existing_w_ids)
        
