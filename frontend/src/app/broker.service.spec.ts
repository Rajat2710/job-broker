import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { BrokerService } from './broker.service';

describe('BrokerService', () => {
  let service: BrokerService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(BrokerService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('advance(10) posts {minutes: 10}', () => {
    service.advance(10).subscribe();
    const request = http.expectOne('/api/sim/advance');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({ minutes: 10 });
    request.flush({});
  });

  it('submit posts the job', () => {
    const job = { team: 'vision', gpus: 2, priority: 'high', estimated_minutes: 30 };
    service.submit(job).subscribe();
    const request = http.expectOne('/api/jobs');
    expect([request.request.method, request.request.body]).toEqual(['POST', job]);
    request.flush({});
  });

  it('cancel posts to the job', () => {
    service.cancel(7).subscribe();
    const request = http.expectOne('/api/jobs/7/cancel');
    expect(request.request.method).toBe('POST');
    request.flush({});
  });
});
