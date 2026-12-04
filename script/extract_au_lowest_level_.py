import psycopg2
import create_table_


def getTableName(schema , tableName):
    return (schema+"." if schema else "") + tableName

def levelToString(level):
    match level:
        case 6:
            return "sixth_order"
        case 5:
            return "fifth_order"
        case 4:
            return "fourth_order"
        case 3:
            return "third_order"
        case 2:
            return "second_order"
        case 1:
            return "first_order"
        case _:
            raise ValueError(f"Invalid level: {level}")

def run(
    conf,
    mcd,
    countryCodes,
    suffix
):
    conn = psycopg2.connect(    user = conf['db']['user'],
                                password = conf['db']['pwd'],
                                host = conf['db']['host'],
                                port = conf['db']['port'],
                                database = conf['db']['name'])
    cursor = conn.cursor()

    try:

        print("EXTRACTING AU LOWEST LEVEL ...", flush=True)

        theme = 'au'
            
        for country in  countryCodes:
            if country not in conf['data']['themes'][theme]['lowest_level']:
                raise ValueError(
                    f"lowest_level not defined in conf file for country '{country}'"
                )
            
            lowestLevel = conf['data']['themes'][theme]["lowest_level"][country]
            lowestLevelStr = levelToString(lowestLevel)
            tableName = conf['data']['operation']['au_init']['table_name_prefix']+str(lowestLevel)

            wTableName = create_table_.createWorkingTable(conf, mcd, theme, tableName, suffix)
            # on crée la table des identifiants mais on ne la remplie pas
            create_table_.createWorkingIdsTable(conf, mcd, theme, tableName, suffix)

            sourceSchema = conf['data']['themes'][theme]['schema']
            tableName = getTableName(sourceSchema, tableName)
            
            auGeometryTableName = conf['data']['operation']['au_matching']['source_tables']['geometry_table']['name']
            auGeometryTableName = getTableName(sourceSchema, auGeometryTableName)
            auNameTableName = conf['data']['operation']['au_matching']['source_tables']['name_table']['name']
            auNameTableName = getTableName(sourceSchema, auNameTableName)


            geometryTableConf = conf['data']['operation']['au_matching']['source_tables']['geometry_table']
            nameTableConf = conf['data']['operation']['au_matching']['source_tables']['name_table']

            geometryTableFields = geometryTableConf['fields']
            nameTableFields = nameTableConf['fields']

            geometryTableAlias = "g"
            nameTableAlias="n"

            sourceFields = geometryTableFields + nameTableFields
            targetFields = [
                f"{geometryTableAlias}.{f}"
                for f in geometryTableFields
            ] + [
                f"{nameTableAlias}.{f}"
                for f in nameTableFields
            ]
            targetFieldsWithoutGeometry = [
                f for f in targetFields
                if geometryTableConf["geometry_field"] not in f
            ]
            targetFields = [
                f"ST_Multi(ST_Union({f}))" if geometryTableConf["geometry_field"] in f else f
                for f in targetFields
            ]
            
            if 'level_field' not in geometryTableConf and 'level_field' not in nameTableConf:
                raise ValueError("level_field not defined in configuration")
            
            levelFieldName = (geometryTableAlias + "." + geometryTableConf['level_field']) if 'level_field' in geometryTableConf else (nameTableAlias + "." + nameTableConf['level_field'])
            countryFieldName = conf['data']['common_fields']['country']
            countryFieldName = (geometryTableAlias if countryFieldName in geometryTableFields else nameTableAlias) + "." + countryFieldName 
            geometryTableJoinKey = geometryTableAlias + "." + conf['data']['operation']['au_matching']['source_tables']['geometry_table']['join_key']
            nameTableJoinKey = nameTableAlias + "." + conf['data']['operation']['au_matching']['source_tables']['name_table']['join_key']

            # --
            query = f"""
                DELETE FROM {wTableName};
                INSERT INTO {wTableName} ({",".join(sourceFields)})
                SELECT {",".join(targetFields)}
                FROM {auGeometryTableName} {geometryTableAlias}
                INNER JOIN {auNameTableName} {nameTableAlias}
                    ON {geometryTableJoinKey} = {nameTableJoinKey}
                WHERE {levelFieldName} = '{lowestLevelStr}' 
                AND {countryFieldName} = '{country}'
                GROUP BY {",".join(targetFieldsWithoutGeometry)};
            """

            print(u'query: {}'.format(query), flush=True)
            
            cursor.execute(query)

    except psycopg2.Error as e:
        print(e)
        raise
    conn.commit()

    cursor.close()
    conn.close()
