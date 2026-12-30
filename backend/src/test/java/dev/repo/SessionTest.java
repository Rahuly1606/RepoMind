package dev.repo;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.web.server.ResponseStatusException;
import static org.junit.jupiter.api.Assertions.*;

class SessionTest {
    @Test void upstreamFailuresRemainDistinctFromAuthorizationErrors() throws Exception {
        var controller = new Application();
        var timeout = controller.upstream(new java.net.http.HttpTimeoutException("internal URL"));
        assertEquals(504, timeout.getStatusCode().value());
        assertFalse(timeout.getBody().get("detail").contains("internal URL"));
        assertEquals(502,controller.upstream(new java.net.ConnectException()).getStatusCode().value());
        assertEquals(429,controller.rejected(new ResponseStatusException(
            org.springframework.http.HttpStatus.TOO_MANY_REQUESTS)).getStatusCode().value());
    }
    @Test void anonymousCannotReadRepositories() throws Exception {
        var response = new Application().api("{}".getBytes(), new MockHttpSession(), null, "call");
        assertEquals(401, response.getStatusCode().value());
    }

    @Test void logoutInvalidatesSession() throws Exception {
        var session = new MockHttpSession();
        new Application().api(new byte[0], session, null, "logout");
        assertTrue(session.isInvalid());
    }

    @Test void throttlesRepeatedCalls() throws Exception {
        var gateway = new Application();
        var session = new MockHttpSession();
        for (int i=0; i<120; i++) gateway.api(new byte[0], session, null, "call");
        var error = assertThrows(ResponseStatusException.class,
            () -> gateway.api(new byte[0], session, null, "call"));
        assertEquals(429, error.getStatusCode().value());
    }
}
