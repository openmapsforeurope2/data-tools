import psycopg2
import create_table_


def getTableName(schema , tableName):
    return (schema+"." if schema else "") + tableName


def run(
    conf,
    mcd,
    theme,
    tables,
    country,
    suffix,
    fromRef,
    reset,
    verbose
):

    conn = psycopg2.connect(    user = conf['db']['user'],
                                password = conf['db']['pwd'],
                                host = conf['db']['host'],
                                port = conf['db']['port'],
                                database = conf['db']['name'])
    cursor = conn.cursor()

    print("EXTRACTING...", flush=True)
    
    theme_schema = conf['data']['themes'][theme]['schema']
    reference_schema = conf['data']['themes'][theme]['r_schema']
    change_detection_schema = conf['data']['themes'][theme]['c_schema']
    id_field = conf['data']['common_fields']['id']
    id_ref = conf['data']['change_detection']['fields']['id_ref']
    id_up = conf['data']['change_detection']['fields']['id_up']

    where_statement_country = conf['data']['common_fields']['country'] + " = '" + country + "'"
    
    if not tables:
        tables = conf['data']['themes'][theme]['tables']
        
    for tb in tables:
        wTableName = create_table_.createWorkingTable(conf, mcd, theme, tb, suffix, reset)
        wIdsTableName = create_table_.createWorkingIdsTable(conf, mcd, theme, tb, suffix, reset)
        sourceSchema = reference_schema if fromRef else theme_schema
        tableSourceName = tb + (conf['data']['reference']['suffix'] if fromRef else "")
        tableSourceName = getTableName(sourceSchema, tableSourceName)
        tableCdName = tb + conf['data']['change_detection']['suffix']
        tableCdName = getTableName(change_detection_schema, tableCdName)

        fields = create_table_.getTableFields(mcd, theme, tb, False)
        fieldsTab = fields.split(",")
        fieldsTab = [x.strip() for x in fieldsTab if "gcms" not in x]
        fields = ",".join(fieldsTab)

        # 1. Copier les objets dans la table de destination
        query = f"""
            INSERT INTO {wTableName} ({fields})
            SELECT {fields}
            FROM {tableSourceName} AS src
            WHERE src.{id_field} IN (
                SELECT cd.{id_ref}::uuid
                FROM {tableCdName} AS cd
                WHERE (
                    cd.{id_up} IS NULL
                    OR (
                        cd.{id_ref} IS NOT NULL
                        AND cd.{id_up} IS NOT NULL
                    )
                )
                AND ({where_statement_country})
            )
            ON CONFLICT ({id_field}) DO NOTHING
            RETURNING {id_field}
        """
    
        try:
           cursor.execute(query)
        except psycopg2.Error as e:
            conn.rollback()
            print(e)
            raise

        # Récupérer les identifiants des objets effectivement copiés
        ids = cursor.fetchall()
        

        # 2. Enregistrer les identifiants dans la table des identifiants
        query_ids = f"""
            INSERT INTO {wIdsTableName} ({id_field})
            SELECT unnest(%s::uuid[])
        """

        try:
            cursor.execute(query_ids, ([row[0] for row in ids],))
        except psycopg2.Error as e:
            conn.rollback()
            print(e)
            raise

        conn.commit()

        

