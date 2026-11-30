import os
import sys
import getopt
from datetime import datetime
import utils
import integrate_


def run(argv):

    arg_conf = ""
    arg_db_name = None
    arg_suffix = ""
    arg_level = None
    arg_verbose = False
    
    try:
        opts, args = getopt.getopt(argv[1:], "c:d:l:s:v", [
            "conf=",
            "dbname=",
            "level=",
            "suffix=",
            "verbose"
        ])
    except getopt.GetoptError as err:
        print(err)
        sys.exit(1)
    
    for opt, arg in opts:
        if opt in ("-c", "--conf"):
            arg_conf = arg
        elif opt in ("-d", "--dbname"):
            arg_db_name = arg
        elif opt in ("-s", "--suffix"):
            arg_suffix = arg
        elif opt in ("-l", "--level"):
            arg_level = arg
        elif opt in ("-v", "--verbose"):
            arg_verbose = True

    print('conf:', arg_conf)
    print('db name:', arg_db_name)
    print('suffix:', arg_suffix)
    print('level:', arg_level)
    print('country codes:', args)
    print('verbose:', arg_verbose)

    #country
    if arg_level is None and len(args) != 1:
        print("One and only one country must be specified in arguments")
        sys.exit(1)

    #conf
    if not os.path.isfile(arg_conf):
        print("The configuration file "+ arg_conf + " does not exist.")
        sys.exit(1)

    conf = utils.getConf(arg_conf)

    #bd conf
    db_conf = {}
    if not os.path.isfile(conf["db_conf_file"]):
        print("The configuration file "+ conf["db_conf_file"] + " does not exist, loading DB conf from environment variables...")
        db_conf = utils.getDbConfFromEnv()
    else:
        db_conf = utils.getConf(conf["db_conf_file"])

    if arg_db_name is not None:
        db_conf["db"]["name"] = arg_db_name

    #merge confs
    conf.update(db_conf)

    print("[START INTEGRATE AU MATCHING] "+datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    try:
        theme = 'au'
        operation = None
        table = []
        country = args[0]

        if arg_level is None :
            operation = 'au_matching'
            table = [ conf['data']['operation']['au_matching']['source_tables']['geometry_table']['name'] ]
        else :
            if country not in conf['data']['themes'][theme]['lowest_level']:
                raise Exception("lowest_level not defined in conf file for country '"+country+"'")

            operation = 'au_init' if arg_level == conf['data']['themes'][theme]['lowest_level'] else 'au_merging'
            table = [ conf['data']['operation'][operation]['table_name_prefix'] + arg_level ]

        integrate_.integrate_operation(
            conf,
            theme,
            table,
            operation,
            "_"+arg_suffix,
            False,
            False,
            arg_verbose
        )

    except Exception as e:
        print(e)
        sys.exit(1)

    print("[END INTEGRATE AU MATCHING] "+datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


if __name__ == "__main__":
    run(sys.argv)