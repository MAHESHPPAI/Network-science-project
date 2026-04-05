import pandas as pd
import numpy as np
import networkx as nx
import matplotlib
matplotlib.use("Agg")   # Force save-only backend for scripts
import matplotlib.pyplot as plt
import seaborn as sns
import community.community_louvain as community_louvain
import random
import warnings
import os

warnings.filterwarnings("ignore")
sns.set_style("whitegrid")
plt.rcParams["figure.figsize"] = (10, 6)

# =========================
# 0. CREATE OUTPUT FOLDER
# =========================
os.makedirs("outputs", exist_ok=True)

# =========================
# 1. LOAD DATA
# =========================
airports = pd.read_csv("data/airports.csv", header=None)
routes = pd.read_csv("data/routes.csv", header=None)

airports.columns = [
    "AirportID", "Name", "City", "Country", "IATA", "ICAO",
    "Latitude", "Longitude", "Altitude", "Timezone",
    "DST", "TzDatabaseTimeZone", "Type", "Source"
]

routes.columns = [
    "Airline", "AirlineID", "SourceAirport", "SourceAirportID",
    "DestinationAirport", "DestinationAirportID", "Codeshare",
    "Stops", "Equipment"
]

print("Airports shape:", airports.shape)
print("Routes shape:", routes.shape)

# =========================
# 2. FILTER U.S. AIRPORTS
# =========================
us_airports = airports[airports["Country"] == "United States"].copy()
us_airports = us_airports[us_airports["IATA"] != r"\N"].copy()

print("Number of U.S. airports with valid IATA:", us_airports.shape[0])

us_iata = set(us_airports["IATA"])

us_routes = routes[
    (routes["SourceAirport"].isin(us_iata)) &
    (routes["DestinationAirport"].isin(us_iata))
].copy()

print("Number of U.S. domestic routes:", us_routes.shape[0])

# =========================
# 3. BUILD WEIGHTED UNDIRECTED GRAPH
# =========================
G = nx.Graph()

for _, row in us_airports.iterrows():
    G.add_node(
        row["IATA"],
        name=row["Name"],
        city=row["City"],
        country=row["Country"],
        lat=row["Latitude"],
        lon=row["Longitude"]
    )

for _, row in us_routes.iterrows():
    src = row["SourceAirport"]
    dst = row["DestinationAirport"]

    if src != dst:
        if G.has_edge(src, dst):
            G[src][dst]["weight"] += 1
        else:
            G.add_edge(src, dst, weight=1)

print("\n===== GRAPH CREATED =====")
print("Nodes:", G.number_of_nodes())
print("Edges:", G.number_of_edges())

# =========================
# 4. BASIC NETWORK METRICS
# =========================
print("\n===== BASIC NETWORK METRICS =====")
print("Full Graph Nodes:", G.number_of_nodes())
print("Full Graph Edges:", G.number_of_edges())
print("Full Graph Density:", nx.density(G))
print("Full Graph Average Clustering Coefficient:", nx.average_clustering(G))

largest_cc = max(nx.connected_components(G), key=len)
Gcc = G.subgraph(largest_cc).copy()

print("\n===== LARGEST CONNECTED COMPONENT (PAPER-STYLE ANALYSIS GRAPH) =====")
print("LCC Nodes:", Gcc.number_of_nodes())
print("LCC Edges:", Gcc.number_of_edges())
print("LCC Density:", nx.density(Gcc))
print("LCC Average Clustering Coefficient:", nx.average_clustering(Gcc))
print("Average Shortest Path Length:", nx.average_shortest_path_length(Gcc))
print("Diameter:", nx.diameter(Gcc))

# =========================
# 5. DEGREE DISTRIBUTION (LCC-BASED)
# =========================
degrees = [d for _, d in Gcc.degree()]
degree_counts = pd.Series(degrees).value_counts().sort_index()

plt.figure(figsize=(10, 6))
plt.hist(degrees, bins=30, edgecolor='black')
plt.title("Degree Distribution of U.S. Flight Network (LCC)")
plt.xlabel("Degree")
plt.ylabel("Frequency")
plt.tight_layout()
plt.savefig("outputs/degree_distribution_hist.png", dpi=300, bbox_inches="tight")
plt.close()

print("\n===== DEGREE STATS (LCC) =====")
print("Average degree:", np.mean(degrees))
print("Maximum degree:", np.max(degrees))

plt.figure(figsize=(10, 6))
plt.scatter(degree_counts.index, degree_counts.values / degree_counts.values.sum())
plt.xscale("log")
plt.yscale("log")
plt.title("Degree Distribution (Log-Log, LCC)")
plt.xlabel("Degree (k)")
plt.ylabel("P(k)")
plt.tight_layout()
plt.savefig("outputs/degree_distribution_loglog.png", dpi=300, bbox_inches="tight")
plt.close()

# =========================
# 5B. POWER-LAW FIT + GAMMA ESTIMATE
# =========================
print("\n===== POWER-LAW FIT =====")
deg_array = np.array(degrees)
deg_array = deg_array[deg_array > 0]

xmin = 1
gamma = 1 + len(deg_array) / np.sum(np.log(deg_array / xmin))
print("Estimated power-law gamma:", round(gamma, 4))

pk = degree_counts.values / degree_counts.values.sum()
k = degree_counts.index.values

plt.figure(figsize=(10, 6))
plt.scatter(k, pk, label="Observed Degree Distribution")
plt.plot(k, k**(-gamma) / np.sum(k**(-gamma)), linestyle='--', label=f"Power-law Fit (γ={gamma:.2f})")
plt.xscale("log")
plt.yscale("log")
plt.title("Power-Law Fit of Degree Distribution")
plt.xlabel("Degree (k)")
plt.ylabel("P(k)")
plt.legend()
plt.tight_layout()
plt.savefig("outputs/powerlaw_fit.png", dpi=300, bbox_inches="tight")
plt.close()

# =========================
# 6. CENTRALITY ANALYSIS
# =========================
print("\n===== COMPUTING CENTRALITIES =====")
degree_centrality = nx.degree_centrality(Gcc)
betweenness_centrality = nx.betweenness_centrality(Gcc)
closeness_centrality = nx.closeness_centrality(Gcc)
eigenvector_centrality = nx.eigenvector_centrality(Gcc, max_iter=1000)

def top_n(d, n=10):
    return pd.DataFrame(d.items(), columns=["Airport", "Score"]).sort_values("Score", ascending=False).head(n)

print("\nTop 10 Degree Centrality")
print(top_n(degree_centrality).to_string(index=False))

print("\nTop 10 Betweenness Centrality")
print(top_n(betweenness_centrality).to_string(index=False))

print("\nTop 10 Closeness Centrality")
print(top_n(closeness_centrality).to_string(index=False))

print("\nTop 10 Eigenvector Centrality")
print(top_n(eigenvector_centrality).to_string(index=False))

# =========================
# 7. COMMUNITY DETECTION (LOUVAIN)
# =========================
print("\n===== COMMUNITY DETECTION (LOUVAIN) =====")
partition = community_louvain.best_partition(Gcc)
num_communities = len(set(partition.values()))
print("Number of Louvain communities detected:", num_communities)

community_sizes = pd.Series(list(partition.values())).value_counts().sort_values(ascending=False)
print("\nLouvain Community sizes:")
print(community_sizes.to_string())

plt.figure(figsize=(12, 10))
pos = nx.spring_layout(Gcc, seed=42)

nx.draw_networkx_nodes(
    Gcc, pos,
    node_size=30,
    cmap=plt.cm.tab20,
    node_color=list(partition.values())
)
nx.draw_networkx_edges(Gcc, pos, alpha=0.2)
plt.title("Community Structure of U.S. Flight Network (Louvain)")
plt.axis("off")
plt.tight_layout()
plt.savefig("outputs/louvain_communities.png", dpi=300, bbox_inches="tight")
plt.close()

# =========================
# 7B. COMMUNITY DETECTION (LABEL PROPAGATION)
# =========================
print("\n===== COMMUNITY DETECTION (LABEL PROPAGATION) =====")
lp_communities = list(nx.algorithms.community.label_propagation_communities(Gcc))
print("Number of Label Propagation communities detected:", len(lp_communities))

lp_sizes = sorted([len(c) for c in lp_communities], reverse=True)
print("\nLabel Propagation Community sizes:")
print(pd.Series(lp_sizes).to_string(index=False))

lp_partition = {}
for i, comm in enumerate(lp_communities):
    for node in comm:
        lp_partition[node] = i

plt.figure(figsize=(12, 10))
nx.draw_networkx_nodes(
    Gcc, pos,
    node_size=30,
    cmap=plt.cm.Set3,
    node_color=[lp_partition[n] for n in Gcc.nodes()]
)
nx.draw_networkx_edges(Gcc, pos, alpha=0.2)
plt.title("Community Structure of U.S. Flight Network (Label Propagation)")
plt.axis("off")
plt.tight_layout()
plt.savefig("outputs/label_propagation_communities.png", dpi=300, bbox_inches="tight")
plt.close()

# =========================
# 8. NULL MODEL COMPARISON
# =========================
print("\n===== NULL MODEL COMPARISON =====")
N = Gcc.number_of_nodes()
M = Gcc.number_of_edges()
p = (2 * M) / (N * (N - 1))

ER = nx.erdos_renyi_graph(N, p, seed=42)
m_ba = max(1, round(M / N))
BA = nx.barabasi_albert_graph(N, m_ba, seed=42)

def safe_avg_shortest_path(graph):
    if nx.is_connected(graph):
        return nx.average_shortest_path_length(graph)
    else:
        largest = max(nx.connected_components(graph), key=len)
        sub = graph.subgraph(largest).copy()
        return nx.average_shortest_path_length(sub)

print("\nReal Network:")
print("Nodes:", Gcc.number_of_nodes())
print("Edges:", Gcc.number_of_edges())
print("Clustering:", nx.average_clustering(Gcc))
print("Avg Path Length:", nx.average_shortest_path_length(Gcc))

print("\nER Random Network:")
print("Nodes:", ER.number_of_nodes())
print("Edges:", ER.number_of_edges())
print("Clustering:", nx.average_clustering(ER))
print("Avg Path Length:", safe_avg_shortest_path(ER))

print("\nBA Scale-Free Network:")
print("Nodes:", BA.number_of_nodes())
print("Edges:", BA.number_of_edges())
print("Clustering:", nx.average_clustering(BA))
print("Avg Path Length:", safe_avg_shortest_path(BA))

real_deg = [d for _, d in Gcc.degree()]
er_deg = [d for _, d in ER.degree()]
ba_deg = [d for _, d in BA.degree()]

plt.figure(figsize=(10, 6))
sns.kdeplot(real_deg, label="Real Network")
sns.kdeplot(er_deg, label="ER Random Network")
sns.kdeplot(ba_deg, label="BA Scale-Free Network")
plt.title("Degree Distribution Comparison")
plt.xlabel("Degree")
plt.ylabel("Density")
plt.legend()
plt.tight_layout()
plt.savefig("outputs/model_comparison_kde.png", dpi=300, bbox_inches="tight")
plt.close()

# =========================
# 9. EXTENSION - ROBUSTNESS ANALYSIS
# =========================
print("\n===== EXTENSION: ROBUSTNESS ANALYSIS =====")

def relative_lcc_size(graph):
    if len(graph.nodes()) == 0:
        return 0
    largest = max(nx.connected_components(graph), key=len)
    return len(largest) / Gcc.number_of_nodes()

def simulate_attack(graph, attack_nodes):
    g = graph.copy()
    lcc_sizes = [relative_lcc_size(g)]

    for node in attack_nodes:
        if node in g:
            g.remove_node(node)
            if len(g.nodes()) > 0:
                lcc_sizes.append(relative_lcc_size(g))
            else:
                lcc_sizes.append(0)
    return lcc_sizes

top_degree_nodes = [x[0] for x in sorted(degree_centrality.items(), key=lambda x: x[1], reverse=True)[:20]]
top_betweenness_nodes = [x[0] for x in sorted(betweenness_centrality.items(), key=lambda x: x[1], reverse=True)[:20]]
top_closeness_nodes = [x[0] for x in sorted(closeness_centrality.items(), key=lambda x: x[1], reverse=True)[:20]]
random_nodes = random.sample(list(Gcc.nodes()), 20)

deg_attack = simulate_attack(Gcc, top_degree_nodes)
bet_attack = simulate_attack(Gcc, top_betweenness_nodes)
clo_attack = simulate_attack(Gcc, top_closeness_nodes)
rand_attack = simulate_attack(Gcc, random_nodes)

plt.figure(figsize=(10, 6))
plt.plot(range(len(deg_attack)), deg_attack, marker='o', label="Degree")
plt.plot(range(len(bet_attack)), bet_attack, marker='o', label="Betweenness")
plt.plot(range(len(clo_attack)), clo_attack, marker='o', label="Closeness")
plt.plot(range(len(rand_attack)), rand_attack, marker='o', label="Random")
plt.title("Relative LCC Size After Node Removal")
plt.xlabel("Number of Nodes Removed")
plt.ylabel("Relative Largest Connected Component Size")
plt.legend()
plt.tight_layout()
plt.savefig("outputs/robustness_analysis.png", dpi=300, bbox_inches="tight")
plt.close()

# =========================
# 9B. CASCADE FAILURE SIMULATION
# =========================
print("\n===== EXTENSION: CASCADE FAILURE SIMULATION =====")

def simulate_cascade(graph, initial_failures, alpha=0.2):
    g = graph.copy()
    original_degree = dict(graph.degree())
    failed = set(initial_failures)
    g.remove_nodes_from(initial_failures)

    changed = True
    while changed and len(g.nodes()) > 0:
        changed = False
        to_fail = []
        for node in list(g.nodes()):
            if g.degree(node) < (1 - alpha) * original_degree[node]:
                to_fail.append(node)
        if to_fail:
            g.remove_nodes_from(to_fail)
            failed.update(to_fail)
            changed = True

    if len(g.nodes()) == 0:
        return 0
    largest = max(nx.connected_components(g), key=len)
    return len(largest) / Gcc.number_of_nodes()

cascade_thresholds = np.linspace(0.05, 0.5, 10)
cascade_sizes = [simulate_cascade(Gcc, top_degree_nodes[:3], alpha=t) for t in cascade_thresholds]

plt.figure(figsize=(10, 6))
plt.plot(cascade_thresholds, cascade_sizes, marker='o')
plt.title("Cascade Failure Simulation")
plt.xlabel("Tolerance Threshold (alpha)")
plt.ylabel("Relative Largest Connected Component Size")
plt.tight_layout()
plt.savefig("outputs/cascade_failure_simulation.png", dpi=300, bbox_inches="tight")
plt.close()

# =========================
# 10. SAVE TABLES
# =========================
top_n(degree_centrality).to_csv("outputs/top_degree_centrality.csv", index=False)
top_n(betweenness_centrality).to_csv("outputs/top_betweenness_centrality.csv", index=False)
top_n(closeness_centrality).to_csv("outputs/top_closeness_centrality.csv", index=False)
top_n(eigenvector_centrality).to_csv("outputs/top_eigenvector_centrality.csv", index=False)

community_sizes.to_csv("outputs/louvain_community_sizes.csv", header=["Size"])
pd.DataFrame({"LabelPropagationCommunitySizes": lp_sizes}).to_csv("outputs/label_propagation_community_sizes.csv", index=False)

# =========================
# SAVE CLEAN SUMMARY REPORT
# =========================
with open("outputs/summary_results.txt", "w", encoding="utf-8") as f:
    f.write("U.S. Flight Network Analysis Summary\n")
    f.write("=" * 50 + "\n\n")

    # -------------------------
    # DATASET INFO
    # -------------------------
    f.write("1. DATASET INFORMATION\n")
    f.write("-" * 30 + "\n")
    f.write(f"Airports dataset shape: {airports.shape}\n")
    f.write(f"Routes dataset shape: {routes.shape}\n")
    f.write(f"Number of U.S. airports with valid IATA: {len(us_airports)}\n")
    f.write(f"Number of U.S. domestic routes: {len(us_routes)}\n\n")

    # -------------------------
    # GRAPH INFO
    # -------------------------
    f.write("2. GRAPH CONSTRUCTION\n")
    f.write("-" * 30 + "\n")
    f.write(f"Full graph nodes: {G.number_of_nodes()}\n")
    f.write(f"Full graph edges: {G.number_of_edges()}\n")
    f.write(f"Largest Connected Component (LCC) nodes: {Gcc.number_of_nodes()}\n")
    f.write(f"Largest Connected Component (LCC) edges: {Gcc.number_of_edges()}\n\n")

    # -------------------------
    # BASIC METRICS
    # -------------------------
    f.write("3. BASIC NETWORK METRICS\n")
    f.write("-" * 30 + "\n")
    f.write(f"Full Graph Density: {nx.density(G):.6f}\n")
    f.write(f"Full Graph Average Clustering Coefficient: {nx.average_clustering(G):.6f}\n")
    f.write(f"LCC Density: {nx.density(Gcc):.6f}\n")
    f.write(f"LCC Average Clustering Coefficient: {nx.average_clustering(Gcc):.6f}\n")
    f.write(f"Average Shortest Path Length (LCC): {nx.average_shortest_path_length(Gcc):.6f}\n")
    f.write(f"Diameter (LCC): {nx.diameter(Gcc)}\n\n")

    # -------------------------
    # DEGREE STATS
    # -------------------------
    f.write("4. DEGREE STATISTICS\n")
    f.write("-" * 30 + "\n")
    f.write(f"Average Degree (LCC): {np.mean(degrees):.6f}\n")
    f.write(f"Maximum Degree (LCC): {np.max(degrees)}\n")
    f.write(f"Estimated Power-Law Gamma: {gamma:.6f}\n\n")

    # -------------------------
    # CENTRALITY RESULTS
    # -------------------------
    f.write("5. CENTRALITY ANALYSIS\n")
    f.write("-" * 30 + "\n")

    f.write("Top 10 Degree Centrality:\n")
    f.write(top_n(degree_centrality).to_string(index=False))
    f.write("\n\n")

    f.write("Top 10 Betweenness Centrality:\n")
    f.write(top_n(betweenness_centrality).to_string(index=False))
    f.write("\n\n")

    f.write("Top 10 Closeness Centrality:\n")
    f.write(top_n(closeness_centrality).to_string(index=False))
    f.write("\n\n")

    f.write("Top 10 Eigenvector Centrality:\n")
    f.write(top_n(eigenvector_centrality).to_string(index=False))
    f.write("\n\n")

    # -------------------------
    # COMMUNITY DETECTION
    # -------------------------
    f.write("6. COMMUNITY DETECTION\n")
    f.write("-" * 30 + "\n")
    f.write(f"Number of Louvain communities detected: {num_communities}\n")
    f.write("Louvain Community Sizes:\n")
    f.write(community_sizes.to_string())
    f.write("\n\n")

    f.write(f"Number of Label Propagation communities detected: {len(lp_communities)}\n")
    f.write("Label Propagation Community Sizes:\n")
    f.write(pd.Series(lp_sizes).to_string(index=False))
    f.write("\n\n")

    # -------------------------
    # NULL MODEL COMPARISON
    # -------------------------
    f.write("7. NULL MODEL COMPARISON\n")
    f.write("-" * 30 + "\n")
    f.write("Real Network:\n")
    f.write(f"  Nodes: {Gcc.number_of_nodes()}\n")
    f.write(f"  Edges: {Gcc.number_of_edges()}\n")
    f.write(f"  Clustering: {nx.average_clustering(Gcc):.6f}\n")
    f.write(f"  Avg Path Length: {nx.average_shortest_path_length(Gcc):.6f}\n\n")

    f.write("ER Random Network:\n")
    f.write(f"  Nodes: {ER.number_of_nodes()}\n")
    f.write(f"  Edges: {ER.number_of_edges()}\n")
    f.write(f"  Clustering: {nx.average_clustering(ER):.6f}\n")
    f.write(f"  Avg Path Length: {safe_avg_shortest_path(ER):.6f}\n\n")

    f.write("BA Scale-Free Network:\n")
    f.write(f"  Nodes: {BA.number_of_nodes()}\n")
    f.write(f"  Edges: {BA.number_of_edges()}\n")
    f.write(f"  Clustering: {nx.average_clustering(BA):.6f}\n")
    f.write(f"  Avg Path Length: {safe_avg_shortest_path(BA):.6f}\n\n")

    # -------------------------
    # ROBUSTNESS ANALYSIS
    # -------------------------
    f.write("8. ROBUSTNESS ANALYSIS\n")
    f.write("-" * 30 + "\n")
    f.write("Relative Largest Connected Component (LCC) size after node removal:\n\n")

    robustness_df = pd.DataFrame({
        "Nodes Removed": list(range(len(deg_attack))),
        "Degree Attack": deg_attack,
        "Betweenness Attack": bet_attack,
        "Closeness Attack": clo_attack,
        "Random Attack": rand_attack
    })
    f.write(robustness_df.to_string(index=False))
    f.write("\n\n")

    # -------------------------
    # CASCADE FAILURE
    # -------------------------
    f.write("9. CASCADE FAILURE SIMULATION\n")
    f.write("-" * 30 + "\n")
    f.write("Relative Largest Connected Component size after cascade failure:\n\n")

    cascade_df = pd.DataFrame({
        "Tolerance Alpha": cascade_thresholds,
        "Relative LCC Size": cascade_sizes
    })
    f.write(cascade_df.to_string(index=False))
    f.write("\n\n")

    f.write("=" * 50 + "\n")
    f.write("Project analysis completed successfully.\n")

print("\n===== DONE =====")
print("Project analysis completed successfully.")
print("All figures and result files saved inside 'outputs/' folder.")