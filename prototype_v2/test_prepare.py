import unittest
import prepare


class BalancedInterestsTests(unittest.TestCase):
    def test_new_interests_do_not_fill_shortlist_before_baseline_queries(self):
        results=[{'results':[{'id':f'{q}-{i}'} for i in range(5)]} for q in range(4)]
        selected={p['id']:p for r in results for p in r['results']}
        shortlist=prepare.balanced_shortlist(selected,results)
        self.assertEqual(len(shortlist),12)
        for q in range(4):
            self.assertEqual(sum(p['id'].startswith(f'{q}-') for p in shortlist),3)

    def test_duplicate_papers_keep_merged_query_provenance(self):
        selected={'shared':{'id':'shared','retrieved_for':['interest','baseline']},'other':{'id':'other'}}
        results=[{'results':[{'id':'shared'}]},{'results':[{'id':'shared'},{'id':'other'}]}]
        self.assertEqual(prepare.balanced_shortlist(selected,results),list(selected.values()))


if __name__=='__main__':unittest.main()
