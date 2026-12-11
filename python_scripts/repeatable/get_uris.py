# This script takes a CSV of object identifiers (ref_ids (archival_objects), digital_object_ids (digital_objects),
# ids (for resources)), a path to the output CSV for storing fetched URIs, object type (archival_object,
# digital_object, resource), and a path to a log folder/directory as inputs. It then does an SQL query searching for
# the matching object on the identifier provided, returning the result (first result), adds to a list and writes
# the list to the output CSV.
import argparse
import csv
import os
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from loguru import logger

sys.path.append(os.path.dirname('python_scripts'))  # Needed to import functions from utilities.py
from python_scripts.utilities import ASpaceDatabase, read_csv, record_error

# Find  and load environment-specific .env file
env_file = find_dotenv(f'.env.{os.getenv("ENV", "dev")}')
load_dotenv(env_file)

def parseArguments():
    """Parses the arguments fed to the script from the terminal or within a run configuration"""
    parser = argparse.ArgumentParser()

    parser.add_argument("idPath", help="path to CSV input file containing IDs", type=str)
    parser.add_argument("uriPath", help="path to the CSV storing URIs for objects", type=str)
    parser.add_argument("recordType", help="digital_object, archival_object, or resource", type=str)
    parser.add_argument("logFolder", help="path to the log folder for storing log files", type=str)

    parser.add_argument("-dR", "--dry-run", help="dry run?", action='store_true')
    parser.add_argument("--version", action="version", version='%(prog)s - Version 1.0')

    return parser.parse_args()

def retrieve_object_json(object_uri, local_aspace):
    """
    Splits the given URI for the object via / and retrieves the object's JSON.
    Args:
        object_uri (DictReader object): the URI of the object
        local_aspace (ASpaceAPI object): an instance of the ASpace API for connecting to the client

    Returns:
        object_json (dict): the JSON metadata for the object URI
    """
    try:
        uri_parts = object_uri['uri'].split('/')
        object_type, object_id = uri_parts[-2], uri_parts[-1]
    except IndexError as split_error:
        record_error('retrieve_object_json() - Failed to split URI', split_error)
        return None
    else:
        if "repositories" in uri_parts:
            repo_uri = f'repositories/{uri_parts[2]}'
            object_json = local_aspace.get_object(object_type, object_id, repo_uri)
        else:
            object_json = local_aspace.get_object(object_type, object_id)
        return object_json


def main(id_path, uri_path, record_type, dry_run=False):
    """
    This script takes a CSV of object identifiers (ref_ids (archival_objects), digital_object_ids (digital_objects),
    ids (for resources)), a path to the output CSV for storing fetched URIs, object type (archival_object,
    digital_object, resource), and a path to a log folder/directory as inputs. It then does an SQL query searching for
    the matching object on the identifier provided, returning the result (first result), adds to a list and writes
    the list to the output CSV.

    The CSV should have the following data structure:
    - Column 1 header = id
    - Column 1 rows = /repositories/repo_id/object/#######

    Args:
        id_path (str): filepath of the CSV file with the object IDs (refIDs, EAD_IDs, identifiers)
        uri_path (str): filepath of the output CSV file for storing URIs
        record_type (str): archival_object, digital_object, or resource
        dry_run (bool): if True, it prints the changed object_json but does not post the changes to ASpace
    """
    as_database = ASpaceDatabase(
        os.getenv("db_un"),
        os.getenv("db_pw"),
        os.getenv("db_host"),
        os.getenv("db_name"),
        os.getenv("db_port"),
    )
    uris = []
    if record_type == "digital_object":
        id_column = "digital_object_id"
    elif record_type == "archival_object":
        id_column = "ref_id"
    elif record_type == "resource":
        id_column = "ead_id"
    else:
        record_error("ERROR: invalid record type", record_type)
        raise ValueError
    for identifier in read_csv(id_path):
        get_uris = ('SELECT '
                    f'CONCAT("repositories/", obj.repo_id, "/{record_type}s/", obj.id) '
                    'FROM '
                    f'{record_type} AS obj '
                    f'WHERE '
                    f'obj.{id_column} = "{identifier["ID"]}"')
        sql_results = as_database.query_database(get_uris)
        if sql_results:
            uris.append([sql_results[0][0]])
        else:
            record_error(f'ERROR - {identifier["ID"]} not found', identifier["ID"])
    # print(uris)
    if dry_run:
        print(f'The following URIs were found: {uris}')
    else:
        with open(uri_path, mode="w", encoding="utf-8", newline="") as csv_write:
            writer = csv.writer(csv_write)
            writer.writerow(['uri'])
            writer.writerows(uris)
            csv_write.close()


# Call with `python get_uris.py <id_filepath>.csv <uri_filepath>.csv <recordType> <logFolder_path> <--dry_run>`
if __name__ == '__main__':
    args = parseArguments()

    # Set up log file
    logger.remove()
    log_path = Path(args.logFolder, 'get_uris_{time:YYYY-MM-DD}.log')
    logger.add(str(log_path), format="{time}-{level}: {message}")

    # Print arguments
    logger.info(f'Running {sys.argv[0]} script with following arguments: ')
    print(f'Running {sys.argv[0]} script with following arguments: ')
    for arg in args.__dict__:
        logger.info(str(arg) + ": " + str(args.__dict__[arg]))
        print(str(arg) + ": " + str(args.__dict__[arg]))

    # Run function
    main(id_path=args.idPath, uri_path=args.uriPath, record_type=args.recordType, dry_run=args.dry_run)
