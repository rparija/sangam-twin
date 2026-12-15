package in.sangam.api;

import java.net.URI;
import java.time.Duration;
import java.util.Set;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.http.ResponseEntity;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;

@SpringBootApplication
@RestController
public class Application {
    private static final Set<String> ROUTES = Set.of("health", "scenario", "results", "results.csv", "comparison.html");
    private final RestClient client;
    private final JdbcTemplate db;
    private final String simulationUrl;

    public Application(@Value("${SIM_URL:http://127.0.0.1:8000}") String simulationUrl, JdbcTemplate db) {
        var factory = new JdkClientHttpRequestFactory();
        factory.setReadTimeout(Duration.ofSeconds(160));
        this.client = RestClient.builder().requestFactory(factory).build();
        this.simulationUrl = simulationUrl;
        this.db = db;
    }

    public static void main(String[] args) {
        SpringApplication.run(Application.class, args);
    }

    @GetMapping("/api/{route}")
    public ResponseEntity<String> forward(@PathVariable String route,
            @RequestParam(defaultValue = "1444") long seed,
            @RequestParam(defaultValue = "40") int size,
            @RequestParam(defaultValue = "4") int severity,
            @RequestParam(name = "run_id", defaultValue = "") String runId,
            @RequestParam(defaultValue = "start") String phase) {
        if (!ROUTES.contains(route)) return ResponseEntity.notFound().build();
        if (!Set.of("start", "shortage", "plan", "execute").contains(phase)) {
            return ResponseEntity.badRequest().header("Content-Type", "application/json").body("{\"error\":\"Unknown phase\"}");
        }
        if (!runId.isEmpty() && !runId.matches("jnpa-[0-9a-f]{16}")) {
            return ResponseEntity.badRequest().header("Content-Type", "application/json").body("{\"error\":\"Invalid run ID\"}");
        }
        String query = "seed=" + seed + "&size=" + size + "&severity=" + severity + "&phase=" + phase;
        String upstreamQuery = runId.isEmpty() ? query : query + "&run_id=" + runId;
        try {
            return client.get().uri(URI.create(simulationUrl + "/api/" + route + "?" + upstreamQuery)).exchange((request, result) -> {
                String body = result.bodyTo(String.class);
                if (route.equals("results") && result.getStatusCode().is2xxSuccessful()) {
                    db.update("""
                        INSERT INTO experiment_result (query_key, result) VALUES (?, CAST(? AS jsonb))
                        ON CONFLICT (query_key) DO UPDATE SET result = excluded.result, refreshed_at = now()
                        """, query, body);
                }
                return ResponseEntity.status(result.getStatusCode())
                    .header("Content-Type", result.getHeaders().getFirst("Content-Type")).body(body);
            });
        } catch (ResourceAccessException e) {
            return ResponseEntity.status(502).header("Content-Type", "application/json")
                .body("{\"error\":\"Simulation service unavailable\"}");
        }
    }
}
