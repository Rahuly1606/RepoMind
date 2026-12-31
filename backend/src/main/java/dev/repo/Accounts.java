package dev.repo;

import jakarta.persistence.*;
import java.util.Map;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.http.HttpStatus;
import org.springframework.security.oauth2.client.authentication.OAuth2AuthenticationToken;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Entity
@Table(name="account")
class Account {
    @Id @Column(length=32) String ownerId;
    @Column(length=80) String displayName;
    boolean enabled;
    long sessionEpoch;
    long lastLogin;
    @Version Long version;

    protected Account() {}
    Account(String owner, String name) {
        ownerId=owner;
        displayName=name;
        enabled=true;
    }
}

interface AccountRepository extends JpaRepository<Account,String> {}

@Service
public class Accounts {
    private final AccountRepository repository;
    @PersistenceContext private EntityManager em;

    Accounts(AccountRepository repository) { this.repository=repository; }

    static String githubOwner(OAuth2AuthenticationToken auth) {
        if (auth==null || !auth.isAuthenticated() || !"github".equals(auth.getAuthorizedClientRegistrationId())) return null;
        Object id=auth.getPrincipal().getAttribute("id");
        if (id==null || !id.toString().matches("[1-9][0-9]{0,19}")) return null;
        return "gh-"+id;
    }

    @Transactional
    public long login(String owner, String name) {
        var account=repository.findById(owner).orElse(null);
        if(account==null) {
            boolean local="development".equals(owner);
            account=repository.saveAndFlush(new Account(owner, name==null || name.isBlank() || name.length()>80 ? owner : name));
            em.createNativeQuery("insert into gateway.external_identity(provider,subject_id,owner_id) values(?1,?2,?3)")
                .setParameter(1,local?"local":"github")
                .setParameter(2,local?owner:owner.substring(3)).setParameter(3,owner).executeUpdate();
        }
        if(!account.enabled) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        account.lastLogin=System.currentTimeMillis();
        return account.sessionEpoch;
    }

    boolean active(String owner, Object epoch) {
        return epoch instanceof Long value && repository.findById(owner)
            .filter(a -> a.enabled && a.sessionEpoch==value).isPresent();
    }

    @Transactional
    public Map<String,Object> profile(String owner, String name, boolean revoke) {
        var account=repository.findById(owner).orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED));
        if(!account.enabled) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        if(name!=null) {
            name=name.strip();
            if(name.isBlank() || name.length()>80 || name.chars().anyMatch(Character::isISOControl))
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
            account.displayName=name;
        }
        if(revoke) account.sessionEpoch++;
        return Map.of("owner",owner,"displayName",account.displayName,"lastLogin",account.lastLogin);
    }
}
