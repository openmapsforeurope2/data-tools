import psycopg2
import create_table_


def getTableName(schema , tableName):
    return (schema+"." if schema else "") + tableName

def run(
    conf,
    mcd,
    theme,
    tables,
    countryCodes,
    suffix,
    xmin,
    xmax,
    ymin,
    ymax,
    reset,
    noData,
    verbose
):
    """
    Extrait les données depuis les tables sources vers leur tables de travail respectives.

    Paramètres:
    conf (objet) : configuration
    theme (str) : thème à extraire
    tables (array) : tables à extraire (si le tableau est vide ce sont toutes les tables du thème qui seront extraites vers leur tables de travail respectives)
    distance (int) : distance d'extraction dans le cas d'une extraction autour de la frontière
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

    where_statement_data = ""
    if countryCodes:
        for country in  countryCodes:
            where_statement_data += (" OR " if where_statement_data else "") + conf['data']['common_fields']['country'] + " LIKE '%"+country+"%'"
        where_statement_data = "("+where_statement_data+")"

    if xmin is not None and xmax is not None and ymin is not None and ymax is not None :
        where_statement_data += (" AND " if where_statement_data else "") + "ST_intersects("+conf['data']['common_fields']['geometry']+", ST_MakeEnvelope("+xmin+", "+ymin+", "+xmax+", "+ymax+", 3035))"
    
    if not tables:
        tables = conf['data']['themes'][theme]['tables']
        
    for tb in tables:
        wTableName = create_table_.createWorkingTable(conf, mcd, theme, tb, suffix)
        wIdsTableName = create_table_.createWorkingIdsTable(conf, mcd, theme, tb, suffix)

        if not noData :
            sourceSchema = conf['data']['themes'][theme]['schema']
            tableName = getTableName(sourceSchema, tb)

            # on recupère tous les noms de champs de la table
            q = "SELECT string_agg(column_name,',') FROM information_schema.columns WHERE column_name NOT LIKE '%gcms%' and table_name = '"+tb+"' "+ ("AND table_schema = '"+sourceSchema+"'") if sourceSchema else ""
            print(u'query: {}'.format(q[:500]), flush=True)
            try:
                cursor.execute(q)
            except psycopg2.Error as e:
                print(e)
                raise
            fields = cursor.fetchone()[0]

            ids = None
            if not reset :
                # on recupere tout les ids deja extraits pour ne pas les extraires a nouveau
                q3 = "SELECT string_agg("+conf['data']['common_fields']['id']+"::character varying,',') FROM "+wIdsTableName
                print(u'query: {}'.format(q3[:500]), flush=True)
                try:
                    cursor.execute(q3)
                except psycopg2.Error as e:
                    print(e)
                    raise
                ids = cursor.fetchone()[0]
                if ids is not None:
                    ids = ids.split(',')
                    ids = "','".join(ids)

            query = ""
            if reset : query += "DELETE FROM "+wTableName+";"
            query += "INSERT INTO "+wTableName+" ("+fields+") SELECT "+fields+" FROM "+tableName

            where_statement_data = (("(" + where_statement_data + ") AND ") if where_statement_data else "") + " NOT gcms_detruit"

            query += (" WHERE " + where_statement_data) if where_statement_data else ""
            
            if not reset and ids is not None:
                query += " AND "+conf['data']['common_fields']['id']+" NOT IN ('"+ids+"')"

            print(u'query: {}'.format(query[:500]), flush=True)
            try:
                cursor.execute(query)
            except psycopg2.Error as e:
                print(e)
                raise
            conn.commit()

            # on enregistre tous les identifiants des objects extraits
            q2 = "DELETE FROM "+wIdsTableName+";"
            q2 += "INSERT INTO "+wIdsTableName+" ("+conf['data']['common_fields']['id']+") SELECT "+conf['data']['common_fields']['id']+" FROM "+wTableName
            print(u'query: {}'.format(q2[:500]), flush=True)
            try:
                cursor.execute(q2)
            except psycopg2.Error as e:
                print(e)
                raise
            conn.commit()

    cursor.close()
    conn.close()
