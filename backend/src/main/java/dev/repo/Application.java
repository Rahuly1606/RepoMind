package dev.repo;

import java.net.URI;
import java.io.IOException;
import java.net.http.*;
import java.net.http.HttpRequest;
import java.time.Duration;
import java.util.*;
import jakarta.servlet.http.HttpSession;
import jakarta.servlet.http.HttpServletResponse;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.boot.*;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizationRequestRedirectFilter;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientService;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import org.springframework.http.*;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.oauth2.client.authentication.OAuth2AuthenticationToken;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@SpringBootApplication
@RestController
public class Application {
    private final HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(4)).build();
    private boolean local;
    @Autowired Accounts accounts;
    @Value("${FRONTEND_URL:}") String origin;
    private final String key = System.getenv("SERVICE_KEY");
    private final String service = System.getenv().getOrDefault("AI_SERVICE_URL","http://127.0.0.1:8000");
    private static final ObjectMapper JSON = new ObjectMapper();

    private class Trace implements AutoCloseable {
        private final String id = UUID.randomUUID().toString().replace("-","");
        private final String span = UUID.randomUUID().toString().replace("-","").substring(0,16);
        private final long start = System.currentTimeMillis();
        private final String route;

        Trace(String route) { this.route=route; }
        HttpRequest request(String owner, byte[] body) {
            return HttpRequest.newBuilder(URI.create(service+route))
                .timeout(Duration.ofSeconds(150)).header("X-Key",key).header("X-Owner",owner)
                .header("traceparent","00-"+id+"-"+span+"-01")
                .header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofByteArray(body)).build();
        }
        public void close() {
            String endpoint=System.getenv("ZIPKIN_URL");
            if(endpoint==null || endpoint.isBlank()) return;
            try {
                var payload=List.of(Map.of("traceId",id,"id",span,"name","POST "+route,
                    "kind","CLIENT","timestamp",start*1000,"duration",Math.max(1,(System.currentTimeMillis()-start)*1000),
                    "localEndpoint",Map.of("serviceName","repomind-gateway")));
                client.sendAsync(HttpRequest.newBuilder(URI.create(endpoint)).timeout(Duration.ofSeconds(2))
                    .header("Content-Type","application/json")
                    .POST(HttpRequest.BodyPublishers.ofByteArray(JSON.writeValueAsBytes(payload))).build(),
                    HttpResponse.BodyHandlers.discarding());
            } catch(IOException | RuntimeException ignored) { /* telemetry is best effort */ }
        }
    }
    public static void main(String[] args) { SpringApplication.run(Application.class, args); }

    @ExceptionHandler(IOException.class)
    ResponseEntity<Map<String,String>> upstream(IOException failure) {
        if (failure instanceof HttpTimeoutException) {
            return ResponseEntity.status(HttpStatus.GATEWAY_TIMEOUT)
                    .body(Map.of("detail", "The repository service timed out. Check indexing or conversation history before retrying."));
        }
        return ResponseEntity.status(HttpStatus.BAD_GATEWAY)
                .body(Map.of("detail", "The repository service is unavailable."));
    }

    @ExceptionHandler(ResponseStatusException.class)
    ResponseEntity<Map<String,String>> rejected(ResponseStatusException failure) {
        return ResponseEntity.status(failure.getStatusCode()).body(Map.of("detail",
            failure.getStatusCode().value()==429 ? "Request limit reached. Retry next minute." : "Request rejected."));
    }

    @Bean
    SecurityFilterChain security(HttpSecurity http, org.springframework.core.env.Environment environment,
                                 ObjectProvider<OAuth2AuthorizedClientService> clients) throws Exception {
        local="development".equals(environment.getProperty("APP_ENV"))
            && Arrays.equals(environment.getActiveProfiles(), new String[]{"development"});
        http.authorizeHttpRequests(a -> a.requestMatchers("/api", "/hooks/github", "/actuator/health", "/oauth2/**", "/login/**").permitAll().anyRequest().denyAll())
            .csrf(c -> c.ignoringRequestMatchers("/api", "/hooks/github"));
        if (!local) {
            if(!validOrigin(origin)) throw new IllegalStateException("FRONTEND_URL must be an HTTPS origin");
            http.addFilterBefore(new LoginGuard(origin),OAuth2AuthorizationRequestRedirectFilter.class);
            http.sessionManagement(s -> s.sessionFixation(f -> f.changeSessionId()));
            http.oauth2Login(o -> o.successHandler((request,response,authentication) -> {
                var token=(OAuth2AuthenticationToken)authentication;
                var owner=Accounts.githubOwner(token);
                try {
                    // OAuth authenticates identity only. Repository credentials are separate.
                    clients.getObject().removeAuthorizedClient(token.getAuthorizedClientRegistrationId(),token.getName());
                    if(owner==null) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
                    long epoch=accounts.login(owner,token.getPrincipal().getAttribute("login"));
                    request.getSession().setAttribute("epoch",epoch);
                    response.sendRedirect(origin);
                } catch(RuntimeException failure) {
                    SecurityContextHolder.clearContext();
                    request.getSession().invalidate();
                    response.sendError(403);
                }
            }));
        }
        return http.build();
    }

    static boolean validOrigin(String value) {
        try {
            URI uri=URI.create(value);
            return "https".equals(uri.getScheme()) && uri.getHost()!=null && uri.getUserInfo()==null
                && uri.getRawPath().isEmpty() && uri.getRawQuery()==null && uri.getRawFragment()==null;
        } catch(IllegalArgumentException invalid){return false;}
    }

    static class LoginGuard extends OncePerRequestFilter {
        private final String origin;
        private long minute;
        private int attempts;
        LoginGuard(String origin){this.origin=origin;}
        private synchronized boolean allowed(){
            long now=System.currentTimeMillis()/60000;
            if(minute!=now){minute=now;attempts=0;}
            return ++attempts<=120;
        }
        protected void doFilterInternal(HttpServletRequest request,HttpServletResponse response,FilterChain chain)
            throws IOException,ServletException {
            String path=request.getRequestURI();
            if(path.equals("/api") && request.getHeader("Origin")!=null && !origin.equals(request.getHeader("Origin"))){
                response.sendError(403);return;
            }
            if(path.equals("/oauth2/authorization/github") && !allowed()){
                response.setHeader("Retry-After","60");response.sendError(429);return;
            }
            chain.doFilter(request,response);
        }
    }

    @PostMapping(value="/hooks/github", consumes="application/json")
    ResponseEntity<String> webhook(@RequestBody byte[] body,
        @RequestHeader("X-Hub-Signature-256") String signature,
        @RequestHeader("X-GitHub-Delivery") UUID delivery,
        @RequestHeader("X-GitHub-Event") String event) throws Exception {
        if (body.length > 2000000) return ResponseEntity.status(413).build();
        var request = HttpRequest.newBuilder(URI.create(System.getenv().getOrDefault(
                "AI_SERVICE_URL","http://127.0.0.1:8000")+"/hooks/github"))
            .timeout(Duration.ofSeconds(15)).header("X-Hub-Signature-256",signature)
            .header("X-GitHub-Event",event).header("X-GitHub-Delivery",delivery.toString())
            .header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofByteArray(body)).build();
        var response = client.send(request,HttpResponse.BodyHandlers.ofString());
        return ResponseEntity.status(response.statusCode()).contentType(MediaType.APPLICATION_JSON)
            .body(response.statusCode() >= 500 ? "{}" : response.body());
    }

    private String authorize(byte[] body, HttpSession session, OAuth2AuthenticationToken auth, String mode) {
        if (body.length > 30000000) throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE);
        synchronized(session) {
            long minute = System.currentTimeMillis()/60000;
            if (!Objects.equals(session.getAttribute("minute"), minute)) {
                session.setAttribute("minute", minute);
                session.setAttribute("count", 0);
            }
            int count = (int) session.getAttribute("count")+1;
            session.setAttribute("count", count);
            if (count > 120) throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS);
        }
        if ("logout".equals(mode)) {
            session.invalidate();
            return null;
        }
        if (local && "login".equals(mode)) {
            session.setAttribute("epoch",accounts.login("development","Local developer"));
            session.setAttribute("owner","development");
        }
        String owner=local?(String)session.getAttribute("owner"):Accounts.githubOwner(auth);
        if(owner!=null && !accounts.active(owner,session.getAttribute("epoch"))){
            session.invalidate();
            return null;
        }
        return owner;
    }

    @PostMapping(value="/api", params="mode=stream", consumes="application/json", headers="X-RepoMind=1")
    void stream(@RequestBody byte[] body, HttpSession session, OAuth2AuthenticationToken auth,
                HttpServletResponse output) throws Exception {
        if(body.length>32000){output.setStatus(413);return;}
        String owner = authorize(body,session,auth,"stream");
        if(owner==null){output.setStatus(401);return;}
        try(var trace=new Trace("/stream")){
            var upstream=client.send(trace.request(owner,body),HttpResponse.BodyHandlers.ofInputStream());
            try(var input=upstream.body()){
                output.setStatus(upstream.statusCode());
                output.setHeader("X-Trace-Id",trace.id);
                output.setHeader("Cache-Control","no-store, no-transform");
                output.setHeader("X-Accel-Buffering","no");
                if(upstream.statusCode()!=200) return;
                output.setContentType("text/event-stream;charset=UTF-8");
                var sink=output.getOutputStream();
                byte[] buffer=new byte[8192];
                for(int n;(n=input.read(buffer))!=-1;){
                    if(!sessionActive(session)) break;
                    sink.write(buffer,0,n);
                    sink.flush();
                }
            } catch(IOException e){
                if(!output.isCommitted()) throw e;
            }
        }
    }

    private static boolean sessionActive(HttpSession session) {
        try { session.getCreationTime(); return true; }
        catch(IllegalStateException expired) { return false; }
    }

    @PostMapping(value="/api", consumes="application/json", headers="X-RepoMind=1")
    ResponseEntity<String> api(@RequestBody byte[] body, HttpSession session, OAuth2AuthenticationToken auth,
                               @RequestParam(defaultValue="call") String mode) throws Exception {
        String owner = authorize(body,session,auth,mode);
        if ("logout".equals(mode)) return ResponseEntity.ok("{}");
        if (owner == null) return ResponseEntity.status(401).body(local ? "\"local\"" : "\"github\"");
        if(Set.of("profile","update-profile","logout-all").contains(mode)){
            String name=null;
            if("update-profile".equals(mode)){
                com.fasterxml.jackson.databind.JsonNode data;
                try { data=JSON.readTree(body); }
                catch(IOException malformed){throw new ResponseStatusException(HttpStatus.BAD_REQUEST);}
                if(data==null || !data.path("displayName").isTextual())throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
                name=data.get("displayName").asText();
            }
            boolean revoke="logout-all".equals(mode);
            var profile=accounts.profile(owner,name,revoke);
            if(revoke)session.invalidate();
            return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(JSON.writeValueAsString(profile));
        }
        try(var trace=new Trace("/action")){
            var response = client.send(trace.request(owner,body),HttpResponse.BodyHandlers.ofString());
            return ResponseEntity.status(response.statusCode()).contentType(MediaType.APPLICATION_JSON)
                .header("X-Trace-Id",trace.id)
                .body(response.statusCode() >= 500 ? "{\"detail\":\"Service error\"}" : response.body());
        }
    }
}
