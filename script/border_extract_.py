import psycopg2
import create_table_


def getTableName(schema , tableName):
    return (schema+"." if schema else "") + tableName


def run(
    conf,
    mcd,
    theme,
    tables,
    radius,
    countryCodes,
    borderCountryCode,
    boundaryType,
    suffix,
    extractAllCountries,
    source,
    reset,
    verbose
):
    """
    Extrait les données depuis les tables sources vers leur tables de travail respectives.

    Paramètres:
    conf (objet) : configuration
    theme (str) : thème à extraire
    tables (array) : tables à extraire (si le tableau est vide ce sont toutes les tables du thème qui seront extraites vers leur tables de travail respectives)
    radius (int) : rayon d'extraction dans le cas d'une extraction autour de la frontière
    countryCodes (array) : codes des pays à extraire
    borderCountryCode (str) : code du pays frontalier (permet de préciser la frontière servant de référence à l'extraction dans le cas ou ce pays ne fait pas partie des données à extraire)
    boundaryType (str) : type de frontières autour desquels extraire les donnèes. Doit être parmi les valeurs : "international","maritime","land_maritime","coastline","inland_water"
    suffix (str) : suffix appliqué aux noms des tables de travail
    fromUp (bool) : indique si l'extraction doit être réalisée depuis la table de mise à jour
    reset (bool) : indique si la table de travail doit être vidée avant d'extraire 
    verbose (bool) : mode verbeux
    """
    conn = psycopg2.connect(    user = conf['db']['user'],
                                password = conf['db']['pwd'],
                                host = conf['db']['host'],
                                port = conf['db']['port'],
                                database = conf['db']['name'])
    cursor = conn.cursor()

    print("EXTRACTING...", flush=True)

    where_statement_boundary = ""
    where_statement_data = ""
    for country in countryCodes:
        where_statement_boundary += (" AND " if where_statement_boundary else "") + conf['data']['common_fields']['country'] + (" = '"+country+"'" if borderCountryCode == False else " LIKE '%"+country+"%'")
        if country != "#":
            where_statement_data += (" OR " if where_statement_data else "") + conf['data']['common_fields']['country'] + (" = '"+country+"'" if borderCountryCode == False else " LIKE '%"+country+"%'")
    where_statement_data = "("+where_statement_data+")" if not extractAllCountries else ""

    if borderCountryCode :
        where_statement_boundary += (" AND " if where_statement_boundary else "") + conf['data']['common_fields']['country'] + " LIKE '%"+borderCountryCode+"%'"

    if boundaryType == "international":
        where_statement_boundary += (" AND " if where_statement_boundary else "") + conf['boundary']['fields']['type'] + " = '" + conf['boundary']['boundary_type_values']['international'] + "'"

    where_statement_boundary += (" AND " if where_statement_boundary else "") + "NOT gcms_detruit"
    
    boundary_statement = "ST_Union(ARRAY((SELECT "+conf['boundary']['fields']['geometry']+" FROM "+getTableName(conf['boundary']['schema'], conf['boundary']['table'])+" WHERE "+where_statement_boundary+")))"
    boundary_buffer_statement = "SELECT ST_SetSRID(ST_Buffer(("+boundary_statement+"),"+ str(radius)+"),3035)" if radius is not None else None

    
    theme_schema = conf['data']['themes'][theme]['schema']
    update_schema = conf['data']['themes'][theme]['u_schema']
    reference_schema = conf['data']['themes'][theme]['r_schema']
    id_field = conf['data']['common_fields']['id']
    
    if not tables:
        tables = conf['data']['themes'][theme]['tables']
        
    for tb in tables:
        # CAS OME2
        wTableName = create_table_.createWorkingTable(conf, mcd, theme, tb, suffix, reset)
        # CAS BDUNI
        # wTableName = create_table_.createBDUniWorkingTable(conf, mcd, theme, tb, suffix, reset)

        wIdsTableName = create_table_.createWorkingIdsTable(conf, mcd, theme, tb, suffix, reset)
        sourceSchema = update_schema if source == "up" else reference_schema if source == "ref" else theme_schema

        # CAS OME2
        fields = create_table_.getTableFields(mcd, theme, tb, False)
        fieldsTab = fields.split(",")
        fieldsTab = [x for x in fieldsTab if "gcms" not in x]
        fields = ",".join(fieldsTab)
        # CAS BDUNI
        # fields = create_table_.getSourceTableFields(conn, theme, tb, False)

        tableSourceName = tb + (conf['data']['update']['suffix'] if source == "up" else conf['data']['reference']['suffix'] if source == "ref" else "")
        tableSourceName = getTableName(sourceSchema, tableSourceName)

        if reset :
            try:
                cursor.execute("DELETE FROM " + wTableName + ";")
                cursor.execute("DELETE FROM "+wIdsTableName+";")
            except psycopg2.Error as e:
                conn.rollback()
                print(e)
                raise

        where_statement_query = ""
        if source is not None :
            #a confirmer qu il n y a pas de colonne gcms_detruit dans tables _up et _ref (ou qu on ne prend pas ce champs en compte)
            where_statement_query = where_statement_data
        else:
            where_statement_query = ((where_statement_data + " AND ") if where_statement_data else "") + "NOT gcms_detruit"
        
        if boundary_buffer_statement is not None :
            where_statement_query += (" AND " if where_statement_query else "") + "ST_Intersects("+conf['data']['common_fields']['geometry']+",("+boundary_buffer_statement+"))"
        
        if 'where' in conf['border_extract'] and conf['border_extract']['where']:
            where_statement_query += (" AND " if where_statement_query else "") + conf['border_extract']['where']

        where_clause = (
            " WHERE " + where_statement_query
            if where_statement_query
            else ""
        )

        # Récupération des identifiants des objets à intégrer
        q1 = (
            "SELECT " + id_field
            + " FROM " + tableSourceName
            + where_clause
        )

        print(u'query: {}'.format(q1[:500]), flush=True)
        try:
            cursor.execute(q1)
        except psycopg2.Error as e:
            conn.rollback()
            print(e)
            raise
        object_ids = [row[0] for row in cursor.fetchall()]

        # Enregistrement des identifiants
        q2 = (
            "INSERT INTO " + wIdsTableName
            + " (" + id_field + ")"
            + " SELECT unnest(%s::uuid[])"
            + " ON CONFLICT (" + id_field + ") DO NOTHING"
        )

        print(u'query: {}'.format(q2[:500]), flush=True)
        try:
            if object_ids:
                cursor.execute(q2, (object_ids,))
        except psycopg2.Error as e:
            conn.rollback()
            print(e)
            raise

        # Insertion des objets correspondants
        if object_ids:
            fields_list = [f.strip() for f in fields.split(",")]

            update_fields = [
                f"{f} = EXCLUDED.{f}"
                for f in fields_list
                if f != id_field
            ]

            q3 = (
                "INSERT INTO " + wTableName
                + " (" + fields + ")"
                + " SELECT " + fields
                + " FROM " + tableSourceName
                + " WHERE " + id_field + " = ANY(%s::uuid[])"
                + " ON CONFLICT (" + id_field + ") DO UPDATE SET "
                + ", ".join(update_fields)
            )

            try:
                cursor.execute(q3, (object_ids,))
            except psycopg2.Error as e:
                conn.rollback()
                print(e)
                raise

        conn.commit()

