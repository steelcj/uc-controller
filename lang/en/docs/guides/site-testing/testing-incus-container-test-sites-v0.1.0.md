# testing-incus-container-test-sites-v0.1.1.md

Flow already reaches `web1` directly at `10.119.134.69`, and the firewall has ports 80 and 443 open. 

1. **Point the names at `web1`** in `/etc/hosts` on flow:

   ```sh
   nano /etc/hosts
   ```

   Content snippet

   ```text
   # web1 test sites, remove after testing
   10.119.134.69 chrissteel.com www.chrissteel.com vishpala.com imata.ca www.imata.ca
   
   ```

2. **Trust Caddy's authority in Firefox:**

​	Go to Settings Search for Manage Certificates    Authorities

![image-20261218215158108](/home/initial/areas/development/uc-controller/lang/en/docs/guides/site-testing/testing-incus-container-test-sites-v0.1.0.assets/image-20261218215158108.png)

Choose **Import** and find `~/web1-caddy-root.crt`

tick "Trust this CA to identify websites"

3. **Open `https://chrissteel.com/`** and the others. Typing `http://` should redirect to HTTPS.

**One caveat:** these are the real domains, so while the `/etc/hosts` line is there, flow sees `web1` instead of the real websites. That's why the comment says to remove it after testing. When you're done, also remove the authority in Firefox. Every new `web1` gets a new one anyway, so a rebuilt container means importing again.
