from qdrant_client import QdrantClient
from qdrant_client.http.models import PointStruct, Filter, HasIdCondition
from ai.openai import get_embedding

qdrant_client = QdrantClient(url="https://patentlyv1.azurewebsites.net/", port=443)

def qdrant_format( result ):
    q = {}
    q['id'] = int(result['_id'])
    q['vector'] = result['values']
    q['payload'] = result['metadata']
    q['payload']['path'] = result['path']

    try:
        del(q['payload']['descriptions'])
        del(q['payload']['claims'])
    except:
        pass 

    return q 

def add_results_to_qdrant( results ):
    points = [ PointStruct(**qdrant_format(x)) for x in results ]
    operation_info = qdrant_client.upload_points(
        collection_name="uspto_test",
        wait=True,
        points = points,
    )
    return operation_info 

def add_or_ignore( result, is_pending ):
    item_id = result['_id']
    if is_pending:
        if hasId( item_id ):
            return 
    
    _ = add_results_to_qdrant( [ result ] )
    return True 


def search( search_term: str ):
    hits = qdrant_client.search(
        collection_name="uspto_test",
        query_vector=get_embedding( search_term ),
        limit=100,
    )    

    return [ x.model_dump() for x in hits ]
    

def get_from_id( id: int ):
    return(  qdrant_client.scroll( collection_name='uspto_test', 
                                            scroll_filter= Filter( must = [ HasIdCondition( has_id = [id])] )))

def hasId( id: int ):
    results, _ = get_from_id( id )
    return( len(results ) )    
