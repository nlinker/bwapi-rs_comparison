#include <algorithm>
#include <cstdio>
#include <vector>
using namespace std;
struct Item { int key; int id; };
static bool lessItem(const Item& a, const Item& b) { return a.key < b.key; }
static unsigned seed = 987654321u;
static unsigned rnd() { seed = seed * 1103515245u + 12345u; return seed >> 16; }
int main() {
    vector<Item> v;
    for (int i = 0; i < 31; ++i) v.push_back({(int)(rnd() % 50), i});
    printf("keys: ");
    for (int i = 0; i < 10; ++i) printf("%d ", v[i].key);
    printf("\nstable: ");
    vector<Item> s = v;
    stable_sort(s.begin(), s.end(), lessItem);
    for (auto& it : s) printf("%d ", it.id);
    printf("\nsort:   ");
    sort(v.begin(), v.end(), lessItem);
    for (auto& it : v) printf("%d ", it.id);
    printf("\n");
    return 0;
}
