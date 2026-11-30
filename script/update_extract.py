import os
import sys
import getopt
from datetime import datetime
import utils
import update_extract_

def run(argv):

    arg_conf = ""
    arg_theme = ""
    arg_tables = []
    arg_db_name = None
    arg_suffix = ""
    arg_from_ref = False
    arg_noreset = False
    arg_reserve_ofua = False
    arg_verbose = False
    
    try:
        opts, args = getopt.getopt(argv[1:], "c:T:t:d:s:rnov", [
            "conf=", 
            "theme=", 
            "table=",
            "dbname=",
            "suffix="
            "from_ref",
            "no_reset",
            "reserve"
            "verbose"
        ])
    except getopt.GetoptError as err:
        print(err)
        sys.exit(1)
    
    for opt, arg in opts:
        if opt in ("-c", "--conf"):
            arg_conf = arg
        elif opt in ("-T", "--theme"):
            arg_theme = arg
        elif opt in ("-t", "--table"):
            arg_tables.append(arg)
        elif opt in ("-d", "--dbname"):
            arg_db_name = arg
        elif opt in ("-s", "--suffix"):
            arg_suffix = arg
        elif opt in ("-r", "--from_ref"):
            arg_from_ref = True
        elif opt in ("-o", "--reserve"):
            arg_reserve_ofua = True
        elif opt in ("-n", "--noreset"):
            arg_noreset = True
        elif opt in ("-v", "--verbose"):
            arg_verbose = True
        
    print('conf:', arg_conf)
    print('theme:', arg_theme)
    print('tables:', arg_tables)
    print('db name:', arg_db_name)
    print('suffix:', arg_suffix)
    print('from ref:', arg_from_ref)
    print('codes:', args)
    print('no reset:', arg_noreset)
    print('reserve data ofua:', arg_reserve_ofua)
    print('verbose:', arg_verbose)

    if len(args) > 2 :
        print("No more than 2 countries are allowed in args")
        sys.exit(1)

    if len(args) == 0 :
        print("At least 1 country must be specified in arg")
        sys.exit(1)

    #conf
    if not os.path.isfile(arg_conf):
        print("The configuration file "+ arg_conf + " does not exist.")
        sys.exit(1)

    conf = utils.getConf(arg_conf)

    #mcd
    if not os.path.isfile(conf["mcd_conf_file"]):
        print("The mcd configuration file "+ conf["mcd_conf_file"] + " does not exist.")
        sys.exit(1)

    mcd = utils.getConf(conf["mcd_conf_file"])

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

    print("[START EXTRACTION] "+datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    try:
        update_extract_.run(
            conf,
            mcd,
            arg_theme,
            arg_tables,
            args,
            "_"+arg_suffix,
            arg_from_ref,
            (not arg_noreset),
            arg_reserve_ofua,
            arg_verbose
        )

    except Exception as e:
        print(e)
        sys.exit(1)

    print("[END EXTRACTION] "+datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


if __name__ == "__main__":
    run(sys.argv)