package dev.repo;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientService;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.AfterAll;
import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.oauth2Login;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest(properties={"APP_ENV=production","spring.profiles.active=production",
 "FRONTEND_URL=https://example.test","GITHUB_CLIENT_ID=test","GITHUB_CLIENT_SECRET=test",
 "spring.datasource.url=jdbc:h2:mem:auth;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1"})
@AutoConfigureMockMvc
class ProductionTest {
 static HttpServer provider;
 @DynamicPropertySource
 static void githubFixture(DynamicPropertyRegistry properties) throws Exception {
    provider=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    provider.createContext("/",exchange->{
        boolean token=exchange.getRequestURI().getPath().equals("/token");
        String payload=token?"{\"access_token\":\"mock-login-only\",\"token_type\":\"Bearer\"}":"{\"id\":456,\"login\":\"fixture\"}";
        byte[] bytes=payload.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type","application/json");
        exchange.sendResponseHeaders(200,bytes.length);
        try(var stream=exchange.getResponseBody()){stream.write(bytes);}
    });
    provider.start();
    String url="http://127.0.0.1:"+provider.getAddress().getPort();
    properties.add("spring.security.oauth2.client.provider.github.token-uri",()->url+"/token");
    properties.add("spring.security.oauth2.client.provider.github.user-info-uri",()->url+"/user");
 }
 @AfterAll static void close(){provider.stop(0);}
 @Autowired OAuth2AuthorizedClientService credentials;
 @Autowired MockMvc mvc;
 @Autowired Accounts accounts;
 @Autowired ClientRegistrationRepository clients;
 @Autowired AccountRepository repository;

 @Test void callbackRotatesSessionAndDiscardsLoginToken() throws Exception {
    var session=new MockHttpSession();
    String old=session.getId();
    var login=mvc.perform(get("/oauth2/authorization/github").session(session)).andReturn();
    String redirect=login.getResponse().getRedirectedUrl();
    String state=org.springframework.web.util.UriComponentsBuilder.fromUriString(redirect).build().getQueryParams().getFirst("state");
    state=java.net.URLDecoder.decode(state,StandardCharsets.UTF_8);
    mvc.perform(get("/login/oauth2/code/github").session(session).param("code","fixture").param("state",state))
       .andExpect(redirectedUrl("https://example.test"));
    assertNotEquals(old,session.getId());
    assertNull(credentials.loadAuthorizedClient("github","456"));
    mvc.perform(post("/api?mode=profile").session(session).contentType("application/json")
       .header("X-RepoMind","1").content("{}")).andExpect(status().isOk()).andExpect(jsonPath("$.owner").value("gh-456"));
 }

 @Test void rejectsInvalidState() throws Exception {
    var session=new MockHttpSession();
    mvc.perform(get("/oauth2/authorization/github").session(session));
    mvc.perform(get("/login/oauth2/code/github").session(session).param("code","fixture").param("state","wrong"))
       .andExpect(redirectedUrl("/login?error"));
    assertNull(session.getAttribute("epoch"));
 }

 @Test void rejectsLocalAndCrossOrigin() throws Exception {
    mvc.perform(post("/api?mode=login").contentType("application/json").header("X-RepoMind","1").content("{}"))
      .andExpect(status().isUnauthorized()).andExpect(content().string("\"github\""));
    mvc.perform(post("/api").header("Origin","https://different.test")).andExpect(status().isForbidden());
    mvc.perform(get("/oauth2/authorization/github")).andExpect(status().is3xxRedirection())
      .andExpect(header().string("Location",org.hamcrest.Matchers.startsWith("https://github.com/login/oauth/authorize")));
    assertFalse(Application.validOrigin("http://example.test"));
    assertFalse(Application.validOrigin("https://user@example.test"));
    assertFalse(Application.validOrigin("https://example.test/path"));
 }

 @Test void profileUsesNumericIdentityAndRevokesExistingSessions() throws Exception {
    long epoch=accounts.login("gh-123","alice");
    var user=oauth2Login().clientRegistration(clients.findByRegistrationId("github"))
      .attributes(a->{a.put("id",123);a.put("login","different");});
    var first=new MockHttpSession();
    var second=new MockHttpSession();
    first.setAttribute("epoch",epoch);
    second.setAttribute("epoch",epoch);
    mvc.perform(post("/api?mode=update-profile").session(first).with(user).contentType("application/json")
      .header("X-RepoMind","1").content("{\"displayName\":\"Ada\",\"owner\":\"gh-222\"}"))
      .andExpect(status().isOk()).andExpect(jsonPath("$.owner").value("gh-123")).andExpect(jsonPath("$.displayName").value("Ada"));
    mvc.perform(post("/api?mode=logout-all").session(first).with(user).contentType("application/json")
      .header("X-RepoMind","1").content("{}")).andExpect(status().isOk());
    mvc.perform(post("/api?mode=profile").session(second).with(user).contentType("application/json")
      .header("X-RepoMind","1").content("{}")).andExpect(status().isUnauthorized());
    assertFalse(accounts.active("gh-123",epoch));
    assertEquals("Ada",accounts.profile("gh-123",null,false).get("displayName"));
    var account=repository.findById("gh-123").orElseThrow();
    account.enabled=false;
    repository.save(account);
    assertFalse(accounts.active("gh-123",account.sessionEpoch));
    assertThrows(org.springframework.web.server.ResponseStatusException.class,()->accounts.login("gh-123","alice"));
 }
}
