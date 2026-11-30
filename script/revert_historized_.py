import psycopg2


def getTableName(schema , tableName):
    return (schema+"." if schema else "") + tableName

def getNumRec(cursor, numRec):
    if numRec < 0:
        # On récupère le numéro de réconciliation
        q = "SELECT nextval('seqnumrec');"
        try:
            cursor.execute(q)
        except psycopg2.Error as e:
            print(e)
            raise
        numRec = str(cursor.fetchall()[0][0])
    return numRec


def run(
    numrecToUndo, conf, theme, tables, only, verbose
):
    """
    Effectue un roll-bak jusqu'au numéro d'étape voulu.

    Paramètres:
    numrecToUndo (int) : réconciliation à "dé-jouer"
    conf (objet) : configuration
    theme (str) : thème sur lequel réaliser le roll-back
    tables (array) : tables sur lesquelles le roll-back doit être réalisé
    only (bool) : indique si seule la réconciliation indiquée doit être annulée ou si toutes les réconciliations postérieures doivent l'être également
    verbose (bool) : mode verbeux
    """
    only = isinstance(only, bool) and only

    conn = psycopg2.connect(    user = conf['db']['user'],
                                password = conf['db']['pwd'],
                                host = conf['db']['host'],
                                port = conf['db']['port'],
                                database = conf['db']['name'])

    conn.set_session(isolation_level='REPEATABLE READ')
    cursor = conn.cursor()

    print("REVERTING...", flush=True)

    # On revert tout un theme si pas d argument sinon on revert les tables passees en argument
    if not tables :
        tables = conf['border-extraction']['data']['themes'][theme]

    id_field = conf['data']['common_fields']['id']
    numrec_field = conf['data']['common_fields']['num_rec']
    theme_schema = conf['data']['themes'][theme]['schema']
    history_schema = conf['data']['themes'][theme]['h_schema']
    numrec_field = conf['data']['common_fields']['num_rec']
    numrec_field_rec = conf['data']['reconciliation']['fields']['num_rec']
    numrecmodif_field = conf['data']['history']['fields']['num_rec_modif']
    ordrefinevol_field = conf['data']['reconciliation']['fields']['ordre_fin_evol']
    recTableName = getTableName(conf['data']['reconciliation']['schema'], conf['data']['reconciliation']['table'])

    # recuperation des reconciliation à traiter
    orderedNumrecs = None
    if only :
        orderedNumrecs = [ numrecToUndo ]
    else:
        # on recupère toutes les reconciliations dont l'ordre_fin_evol est supérieure à l'ordre_fin_evol du numrec cible
        ordrefinevolStatement = "(SELECT "+ordrefinevol_field+" FROM "+recTableName+" WHERE "+numrec_field_rec+"="+numrecToUndo+")"
        
        q0 = "SELECT "+numrec_field_rec+", "+ordrefinevol_field+" FROM "+recTableName+" WHERE "+ordrefinevol_field+">="+ordrefinevolStatement+" ORDER BY "+ordrefinevol_field+" DESC"
        print(u'q0: {}'.format(q0[:500]), flush=True)
        try:
            cursor.execute(q0)
        except Exception as e:
            print(e)
            raise
        orderedNumrecs = [ t[0] for t in cursor.fetchall() ]

    #--
    for numrec in orderedNumrecs:

        currentNumrec = -1
        rec_nb_obj = 0

        for tb in tables:

            tableName = getTableName(theme_schema, tb)
            hTableName = getTableName(history_schema, tb)+conf['data']['history']['suffix']
            
            # on fait la mise à jour inverse pour les objets présent dans l'historique
            q2 = "SELECT "+id_field+" FROM "+hTableName+" WHERE "+numrecmodif_field+" = "+str(numrec)
            print(u'q2: {}'.format(q2[:500]), flush=True)
            try:
                cursor.execute(q2)
            except psycopg2.Error as e:
                print(e)
                raise
            tuples_m = cursor.fetchall()
            ids_m_quoted = [ "'"+t[0]+"'" for t in tuples_m ]

            ## on liste les objets créés
            q4 = "SELECT "+id_field+" FROM "+tableName+" WHERE gcms_detruit = false AND gcms_date_modification is NULL AND "+numrec_field+" = "+str(numrec)
            q4 += " UNION SELECT "+id_field+" FROM "+hTableName+" WHERE gcms_detruit = false AND gcms_date_modification is NULL AND "+numrec_field+" = "+str(numrec)
            print(u'q4: {}'.format(q4[:500]), flush=True)
            try:
                cursor.execute(q4)
            except psycopg2.Error as e:
                print(e)
                raise
            tuples_c = cursor.fetchall()
            ids_c_quoted = [ "'"+t[0]+"'" for t in tuples_c ]

            # déplacement dans la table historique des objets avant mise à jour
            ids_mrc_quoted = ids_m_quoted + ids_c_quoted

            if not ids_mrc_quoted :
                continue

            currentNumrec = getNumRec(cursor, currentNumrec)

            # mise à jour
            ## on recupere les noms des champs
            q6 = "SELECT string_agg(column_name,',') FROM information_schema.columns WHERE table_name = '"+tb+"' "+ ("AND table_schema = '"+theme_schema+"'") if theme_schema else ""
            print(u'q6: {}'.format(q6[:500]), flush=True)
            try:
                cursor.execute(q6)
            except psycopg2.Error as e:
                print(e)
                raise
            _fields = cursor.fetchone()[0]

            ## mise à jour des objets modifié
            if ids_m_quoted :
                fields_to_update = []

                for field in _fields.split(","):
                    if field == id_field:
                        continue
                    if field == numrec_field:
                        continue
                    if field in ("begin_lifespan_version", "end_lifespan_version"):
                        continue
                    if "gcms_date" in field:
                        continue

                    # if field ==  "begin_lifespan_version":
                    #     value = "NOW()"
                    # elif field ==  "gcms_date_modification":
                    #     value = "NOW()"
                    # ## normalement les champs suivants sont forcement nuls
                    # # elif field ==  "end_lifespan_version":
                    # #     value = "NULL"
                    # # elif field ==  "gcms_date_destruction":
                    # #     value = "NULL"
                    
                    fields_to_update.append(f"{field} = h.{field}")

                if fields_to_update:
                    q7 = (
                        f"UPDATE {tableName} AS t "
                        f"SET {', '.join(fields_to_update)} "
                        f"FROM {hTableName} AS h "
                        f"WHERE t.{id_field} = h.{id_field} "
                        f"AND h.{numrecmodif_field} = %s"
                    )

                    print(f"q7: {q7[:500]}", flush=True)
                    
                    try:
                        cursor.execute(q7, (numrec,))
                    except psycopg2.Error as e:
                        print(e)
                        raise

            ## mise à jour des objets créés à tuer
            if ids_c_quoted :
                # q9 = "UPDATE "+tableName+" SET gcms_detruit = true, "+numrec_field+" = "+currentNumrec+", end_lifespan_version = NOW(), gcms_date_destruction = NOW()"
                q9 = "UPDATE "+tableName+" SET gcms_detruit = true"
                q9 += " WHERE "+id_field+" IN ("+",".join(ids_c_quoted)+")"
                print(u'q9: {}'.format(q9[:500]), flush=True)
                try:
                    cursor.execute(q9)
                except psycopg2.Error as e:
                    print(e)
                    raise

            rec_nb_obj += len(ids_mrc_quoted)

        if rec_nb_obj == 0 :
            print("Aucune modification, abandon de la réconciliation inverse", flush=True)
            return
        
        print("Enregistrement de la réconciliation inverse "+currentNumrec , flush=True)

        targetTables = [getTableName(theme_schema, tb) for tb in tables]
        q10 = "SELECT ign_gcms_finalize_transaction(" \
                +currentNumrec+',' \
                "-1," \
                "'"+",".join(targetTables)+"'," \
                "NULL," \
                "NULL," \
                "'UNDO'," \
                "'revert reconciliation "+str(numrec)+"'," \
                "ST_GeomFromText('MultiPolygon(((9 9, 9 9, 9 9, 9 9)))')," \
                +str(rec_nb_obj)+"," \
                "NULL," \
                "NULL" \
            ")"
        print(u'q10: {}'.format(q10[:500]), flush=True)
        try:
            cursor.execute(q10)
        except psycopg2.Error as e:
            print(e)
            raise

        conn.commit()
    cursor.close()
    conn.close()
