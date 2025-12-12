from data_agent.graph import graph
import json
import asyncio

async def main():

    doc_path = 'car_report.md'
    
    doc_info = {
        'doc_path': doc_path
    }

    response = await graph.ainvoke({'doc_info': doc_info})

    # with open('doc_structure.json', 'w') as f:
    #     f.write(json.dumps(response['doc_structure'], indent=2, ensure_ascii=False))

    # with open('chunks.json', 'w') as f:

    #     chunk_list = [chunk.model_dump() for chunk in response['chunks']]
    #     json.dump(chunk_list, f, indent=2, ensure_ascii=False)


    # with open('points.json', 'w') as f:
    #     point_list = [point.model_dump() for point in response['points']]
    #     json.dump(point_list, f, indent=2, ensure_ascii=False)


    # with open('doc_node.json', 'w') as f:
    #     json.dump(response['doc_node'], f, indent=2, ensure_ascii=False)

    # print('end')


if __name__ == "__main__":
    asyncio.run(main())